#!/usr/bin/env bash
set -euo pipefail
: "${CLIENT_NODE:?Set CLIENT_NODE to your ARM64 client/mock Kubernetes node}"
: "${SERVER_NODE:?Set SERVER_NODE to your x86_64 SUT Kubernetes node}"
CLIENT_ARCH="${CLIENT_ARCH:-arm64}"
SERVER_ARCH="${SERVER_ARCH:-amd64}"
BENCH_LABEL="${BENCH_LABEL:-centaur-full-20261219}"

cleanup() {
  kubectl delete ns bench-centaur-full bench-centaur-sandbox-system bench-hanzo-full bench-client --ignore-not-found --wait=false >/dev/null 2>&1 || true
  kubectl delete crd,clusterrole,clusterrolebinding -l "bench=${BENCH_LABEL}" --ignore-not-found --wait=false >/dev/null 2>&1 || true
}
trap cleanup EXIT

mkdir -p bin/linux-${CLIENT_ARCH} bin/linux-${SERVER_ARCH} pq-pki results
CGO_ENABLED=0 GOOS=linux GOARCH="${CLIENT_ARCH}" go build -trimpath -ldflags="-s -w" -o "bin/linux-${CLIENT_ARCH}/driver" ./cmd/driver
CGO_ENABLED=0 GOOS=linux GOARCH="${CLIENT_ARCH}" go build -trimpath -ldflags="-s -w" -o "bin/linux-${CLIENT_ARCH}/cpdriver" ./cmd/cpdriver
CGO_ENABLED=0 GOOS=linux GOARCH="${SERVER_ARCH}" go build -trimpath -ldflags="-s -w" -o "bin/linux-${SERVER_ARCH}/egress" ./cmd/egress

go run ./cmd/driver gen-pq-pki --out ./pq-pki \
  --dns "localhost,hanzo-zen,hanzo-egress,hanzo-cloud,hanzo-ingress,hanzo-zen.bench-hanzo-full.svc.cluster.local,hanzo-egress.bench-hanzo-full.svc.cluster.local,hanzo-cloud.bench-hanzo-full.svc.cluster.local"

echo "Built binaries and generated Pure-PQ ML-DSA-65 PKI for CLIENT_NODE=${CLIENT_NODE} SERVER_NODE=${SERVER_NODE}."
echo "Both stacks run sequentially with total stack cap 4000m CPU / 4096Mi memory:"
echo "  Test 1 (Control plane): cpdriver --concurrencies 1,16,64 --warmup 1s --trial-dur 2s --trials 5"
echo "  Test 2 (Paced LLM 2.0ms TTFT + 64x100us): driver run --concurrencies 1,24,64,256 --warmup 1s --trial-dur 2s --trials 5"
echo "  Test 3 (Unpaced 0ms sleep): driver run --concurrencies 64,256 --warmup 1s --trial-dur 2s --trials 5"
echo "  Monitor: SERVER_NODE=${SERVER_NODE} ./scripts/stack_monitor.py <ns-csv> <out.json> [once|loop]"
