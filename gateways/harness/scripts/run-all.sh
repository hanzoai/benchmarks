#!/usr/bin/env bash
# Prepare the AI-gateway benchmark: cross-compile the driver (client + mock LLM),
# the ZAP egress relay and the Envoy ext_proc server, mint an ephemeral
# ML-DSA-65 PKI, and create the benchmark namespace with its two secrets.
#
#   CLIENT_NODE=<node> SERVER_NODE=<node> bash scripts/run-all.sh       # prepare
#   bash scripts/run-all.sh down                                        # delete the namespace
#
# SUT deployment and the per-SUT driver invocations are listed in ../README.md.
set -euo pipefail
cd "$(dirname "$0")/.."

NS="${NS:-bench-gateways}"

if [[ "${1:-}" == "down" ]]; then
  kubectl delete ns "$NS" --ignore-not-found --wait=false
  exit 0
fi

: "${CLIENT_NODE:?Set CLIENT_NODE to your Kubernetes client node name}"
: "${SERVER_NODE:?Set SERVER_NODE to your Kubernetes server node name}"
CLIENT_ARCH="${CLIENT_ARCH:-arm64}"
SERVER_ARCH="${SERVER_ARCH:-amd64}"
# Placeholder upstream key the mock LLM checks for; it guards nothing real.
UPSTREAM_KEY="${UPSTREAM_KEY:-bench-upstream-custody-key}"

mkdir -p bin results
CGO_ENABLED=0 GOOS=linux GOARCH="$CLIENT_ARCH" go build -trimpath -ldflags="-s -w" -o bin/driver ./cmd/driver
CGO_ENABLED=0 GOOS=linux GOARCH="$SERVER_ARCH" go build -trimpath -ldflags="-s -w" -o bin/egress ./cmd/egress
CGO_ENABLED=0 GOOS=linux GOARCH="$SERVER_ARCH" go build -trimpath -ldflags="-s -w" -o bin/extproc ./cmd/extproc

SANS="localhost,hanzo-zen,hanzo-egress"
for svc in hanzo-zen hanzo-egress; do SANS="$SANS,$svc.$NS,$svc.$NS.svc"; done
go run ./cmd/driver gen-pq-pki --out ./pq-pki --dns "$SANS"

kubectl create ns "$NS" --dry-run=client -o yaml | kubectl apply -f -
kubectl -n "$NS" create secret generic pq-zap-tls \
  --from-file=ca.crt=pq-pki/ca.crt --from-file=tls.crt=pq-pki/tls.crt --from-file=tls.key=pq-pki/tls.key \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n "$NS" create secret generic egress-custody-key \
  --from-literal=upstream-key="$UPSTREAM_KEY" \
  --dry-run=client -o yaml | kubectl apply -f -

cat <<EOF
Prepared ns/$NS (client=$CLIENT_NODE/$CLIENT_ARCH, server=$SERVER_NODE/$SERVER_ARCH).
Binaries: $(pwd)/bin   PKI: $(pwd)/pq-pki
Mock LLM (client node):   driver serve-mock --addr :19000 --ttft 2ms --itl 100us --expect-key "$UPSTREAM_KEY"   # Workload 2: --ttft 0 --itl 0
Driver   (client node):   driver run --name <sut> --url <url> --concurrencies 1,24,64,256 \\
                            --warmup 1000ms --trial-dur 2000ms --trials 5 --out results/<sut>.json
RAM      (any kubectl):   SERVER_NODE=$SERVER_NODE NS=$NS python3 scripts/ram_monitor.py <pod> results/<sut>-ram.json
Teardown:                 bash scripts/run-all.sh down
EOF
