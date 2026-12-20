# AI Gateways Head-to-Head & `zap-proto.io/go v1.9.10` Pooled Pure-PQ Benchmark

Cross-node switched-LAN benchmark comparing **Hanzo Egress** and **Hanzo Full Stack (`hanzo-zen` + `hanzo-egress`)** — both pre-fix (`v1.9.9` / `sha-7e34f3f2d`) and post-fix (`v1.9.10` / `sha-3932d6de9` + `egress sha-8243872d`) — against **Envoy v1.33 + Go gRPC `ext_proc`**, **Paradigm Centaur `iron-proxy` v2026.12.18**, **Bifrost v2.9.2**, **Portkey v1.15.2**, and **LiteLLM v1.114.2**.

- **Interactive Benchmark Sheet:** <https://hanzo.ai/benchmarks#infrastructure>
- **Committed Datasets:**
  - [`data/ai-gateway-competitors.json`](data/ai-gateway-competitors.json) — Suite A/B baseline (`v1.9.9` / `sha-7e34f3f2d`, paced Workload 1, `2026-12-19T09:18:16Z`)
  - [`data/fullstack-pooled-v1.9.10.json`](data/fullstack-pooled-v1.9.10.json) — Post-fix `v1.9.10` pooled Pure-PQ mTLS 1.3 (paced Workload 1 + unpaced Workload 2 saturation ceiling, `2026-12-19T10:27:49Z`)
  - [`frameend-ablation/`](frameend-ablation/README.md) — 6-step `FrameEnd` ablation (`c1_original` through `c6_complete`, `10 × 20 s` trials, `0` errors)
  - [`egress-production/`](egress-production/README.md) — Unmodified production `hanzoai/egress@8243872d` (`/v1/route/` `852.8k tok/s` = `93.0%` parity with relay harness, `/v1/relay` `578.5k`, `inflightWho=16` `429`)
  - [`egress-turbo/`](egress-turbo/README.md) — Turbo `hanzoai/egress@dd0bc7c` (PR `#12`, `1900m / 1280Mi` 1:1 parity, Pure-PQ `MLKEM1024 + ML-DSA-65 + MLDSA65 + mlockall + span=4 scrub + JSONL audit`): **`1,503,484 ± 151,312 tok/s`** unpaced `C=256` (`1.70×` vs. Centaur `iron-proxy` `884.4k`, `2.99×` vs. prior `@570620a`), `1,405,579 tok/s` `C=64` (`1.75×`), `830,698 tok/s` paced `C=256` (`16.31` vs. `17.26 ms` median TTFT), `0` errors across `531,100` streams

## Hardware & Testbed

- **Client + Deterministic Mock LLM:** ARM64 physical host (`linux/arm64`, `2 vCPU / 1 GiB` cap, CPU-only).
- **Gateway Host (SUT):** x86_64 physical host (`linux/amd64`, strict `4 vCPU / 4 GiB` pod cap, sequential 1 SUT at a time, zero GPU touch).
- **Workloads:**
  - *Workload 1 (paced):* `2.0 ms` TTFT + `64 × 100 µs` SSE chunks (`4` tokens/chunk = `256` tokens/stream, ideal `8.3 ms`), `1,000 ms` warmup + `5 × 2,000 ms` trials at `C = 1, 24, 64, 256`, Student-t 95% CI (`n=5, df=4, t=2.7764`), `HdrHistogram-go v1.4.0`.
  - *Workload 2 (unpaced saturation ceiling):* `0 ms` TTFT + `0 µs` inter-chunk delay (`256` tokens/stream), `5 × 2,000 ms` trials at `C = 64, 256`.
- **Pure-PQ mTLS 1.3 Gate (Hanzo ZAP):** `TLS 1.3 / MLKEM1024 / TLS_AES_128_GCM_SHA256 / peer=ML-DSA-65 / local=ML-DSA-65 / classical_downgrade_blocked=True`.

## Pinned Image Digests

| System | Pinned Image Digest |
|---|---|
| Hanzo Egress `v1.9.10` (post-fix) | `oci.hanzo.ai/hanzoai/egress:sha-8243872d@sha256:a997686707e695395f5821c6ed7884ae56a6dee270339d4c1a4c490682c7b9a3` |
| Hanzo Zen `sha-3932d6de9` (post-fix) | `oci.hanzo.ai/hanzo-inc/zen:sha-3932d6de9@sha256:f3c5cb5e12c289579893e383da37010a06e037694dde544f8ce8a2f3da1278a4` |
| Hanzo Egress `v1.9.9` (pre-fix baseline) | `oci.hanzo.ai/hanzoai/egress:sha-9cda7702@sha256:cb30265f1ba54a07ca891e28d81f4155f26cb82ccf74ee725d18699de76841d8` |
| Hanzo Zen `sha-7e34f3f2d` (pre-fix baseline) | `oci.hanzo.ai/hanzo-inc/zen:sha-7e34f3f2d@sha256:606a2d9b6661adb0242c40a947b8b8fc4f50f048b3d35cf1ac0cbdc53e75e2c2` |
| Envoy `v1.33` (+ Go gRPC `ext_proc`) | `envoyproxy/envoy:v1.33-latest@sha256:412756b68fdc694dd2bea90fa6b64a654b5ca6cbb8cc6a324c669eace5052496` |
| Paradigm Centaur `iron-proxy` `v2026.12.18` | `ghcr.io/paradigmxyz/centaur/centaur-iron-proxy:v2026.12.18@sha256:4862485a974b7fc21eac86489faf34c88dd7856777380d5b4926c27c2baec5c6` |
| Bifrost `v2.9.2` | `maximhq/bifrost:latest@sha256:16b9fde0365c502d1b5a385d3c1b35b4e62b26e6eaa68161748d94ceaaf39778` |
| Portkey `v1.15.2` | `portkeyai/gateway:latest@sha256:552b53994ffe08149af5d0de9c3e810d85d9d14d7b4cac7c0ade8bc48787d26c` |
| LiteLLM `v1.114.2` | `ghcr.io/berriai/litellm:main-stable@sha256:485aeebdc9bf05f88d8c1d813cc2d67c5f61865647d7f65e3bc6dbcc0ce13636` |

## One-Command Prepare & Run

Requires `kubectl`, `go >= 1.27` (stdlib `crypto/mldsa`), `openssl`, and `python3`.

```bash
# 1. Cross-compile driver, egress relay, ext_proc, mint ephemeral ML-DSA-65 PKI, create ns/bench-gateways
CLIENT_NODE=<arm64-client-node> SERVER_NODE=<amd64-server-node> bash gateways/harness/scripts/run-all.sh

# 2. On client node: start deterministic mock LLM
#    Workload 1 (paced):   ./bin/driver serve-mock --addr :19000 --ttft 2ms --itl 100us --expect-key bench-upstream-custody-key
#    Workload 2 (unpaced): ./bin/driver serve-mock --addr :19000 --ttft 0 --itl 0 --expect-key bench-upstream-custody-key

# 3. For each SUT deployed sequentially in ns/bench-gateways (4 vCPU / 4 GiB cap):
./bin/driver run --name <sut> --url <sut-url> --concurrencies 1,24,64,256 --warmup 1000ms --trial-dur 2000ms --trials 5 --out results/<sut>.json
SERVER_NODE=<amd64-server-node> NS=bench-gateways python3 gateways/harness/scripts/ram_monitor.py <pod> results/<sut>-ram.json

# 4. Tear down ephemeral namespace
bash gateways/harness/scripts/run-all.sh down
```

## Notes & Boundaries

- Pre-fix `hanzo-zen:sha-7e34f3f2d` re-dialed Pure-PQ mTLS 1.3 per request (`+13 ms`, capping 2-hop throughput near `60k tok/s`). Pooling + `FrameEnd` drain in `sha-3932d6de9` + `zap-proto.io/go v1.9.10` (`ALPN zap-stream/1`) lifted Full Stack to `797,461 tok/s` (`C=64`, `13.78×`) and `598,605–659,689 tok/s` (`C=256`, `10.55×–11.83×`).
- Envoy `v1.33` + Go gRPC `ext_proc` ran plaintext HTTP/1.1 + plaintext gRPC loopback with lower peak RSS in paced Suite A (`32.8 MiB` vs Egress `53.8 MiB` pre-fix / `95.9 MiB` `v1.9.10`) and lower unpaced `C=256` TTFT p99 (`67.07 ms` vs `121.15 ms`).
- On Workload 2 unpaced `C=64`, Centaur `iron-proxy` posted a higher mean (`1,051,168 ± 518,045` tok/s) with wide variance before collapsing at `C=256` (`24,341 tok/s`, `50.17%` error rate: `2,096 / 4,178` failed).
- LiteLLM `v1.114.2` (4 workers) idled at `3,631.8 MiB` and OOMKilled at `C=256` (`40,243 / 40,243` failed).

## Submitting Results

1. Run the harness on two isolated nodes and save JSON outputs under `gateways/results/<date>-<arch>.json`.
2. Strip internal hostnames, private RFC1918 IPs, and tokens before committing.
3. Include pinned image digests, hardware specs (CPU model/core count, RAM, NIC speed), trial count, CI method, and any errors/OOMs.
4. Open a PR against `hanzoai/benchmarks`.
