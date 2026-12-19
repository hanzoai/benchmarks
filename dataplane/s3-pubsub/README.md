# Cross-Host Data-Plane Benchmark: Object Store (S3 vs. MinIO) & Event Bus (PubSub vs. NATS)

Real cross-host switched Ethernet LAN (`1 Gbps` class) benchmark comparing **Hanzo S3 (`v1.0.50`, Pure-PQ mTLS 1.3 ZAP)** vs. **MinIO (`RELEASE.2026-12-14`, HTTP/1.1 TLS 1.3)** and **Hanzo PubSub (`v1.5.3`, Quasar PQ Consensus + Pure-PQ mTLS 1.3)** vs. **Vanilla NATS JetStream (`v2.15.4`, TLS 1.3 mTLS)**.

- **Interactive Benchmark Sheet:** <https://hanzo.ai/benchmarks#infrastructure>
- **Committed Dataset:** [`data/sota-dataplane-s3-pubsub.json`](data/sota-dataplane-s3-pubsub.json) (`2026-12-19`)

## Hardware & Protocol

- **Client Host:** ARM64 physical host (`linux/arm64`, 20-core ARMv9), `2 CPU / 1 GiB` cap, CPU-only.
- **Server Host (SUT):** x86_64 physical host (`linux/amd64`, Intel Xeon E5-2680 v4 @ 2.40 GHz), `4 CPU / 4 GiB` cap, local-disk `emptyDir` (`ext4/overlayfs`), wiped between runs.
- **Network Baseline:** Switched LAN TCP connect RTT `p50 = 1.29 ms`, `min = 0.83 ms`, `p95 = 2.06 ms`, `p99 = 2.53 ms` (`n = 55`).
- **Trials & CI:**
  - *Suite A (Object Store):* `1.5 s` warmup discard + `4 × 2.5 s` trials, Student-t 95% CI (`df = 3`).
  - *Suite B (Event Bus):* `1.5 s` warmup discard + `5 × 2.5 s` trials, Student-t 95% CI (`df = 4`).
- **Metrics:** Exact sorted latencies (`p50/p95/p99/p99.9`), `runtime.MemStats` client allocations, and cAdvisor cgroup v2 RAM/CPU.

## Pinned Images

| Suite | SUT | Image | Wire Crypto |
|---|---|---|---|
| A (Object Store) | Hanzo S3 | `oci.hanzo.ai/hanzoai/s3:v1.0.50` | Pure-PQ mTLS 1.3 (`MLKEM1024 + ML-DSA-65`) on ZAP `:18901` |
| A (Object Store) | MinIO | `cgr.dev/chainguard/minio:latest` (`RELEASE.2026-12-14T00-10-59Z`, Go 1.27.5) | TLS 1.3 (`X25519MLKEM768 + ECDSA-P256`), HTTP/1.1 keep-alive, `UNSIGNED-PAYLOAD` |
| B (Event Bus) | Hanzo PubSub | `oci.hanzo.ai/hanzoai/pubsub:1.5.3` | Pure-PQ mTLS 1.3 (`MLKEM1024 + ML-DSA-65`) + Quasar `bls12381+mldsa65` (`:9223`) |
| B (Event Bus) | Vanilla NATS | `nats:2-alpine` (`v2.15.4`) | TLS 1.3 mTLS (`X25519MLKEM768 + ECDSA-P256`) `:4222` |

## Inspect the Committed Dataset

```bash
python3 -c "import json; d=json.load(open('dataplane/s3-pubsub/data/sota-dataplane-s3-pubsub.json')); print(json.dumps(d['cgroup_and_lifecycle'], indent=2))"
```

## Honest Notes & Known Gaps

- **Object Store (Suite A):** Hanzo S3 wins `4 KiB GET C=64` (`13,010.7` vs `7,422.0 ops/s`, `1.75×`), every PUT tier (`2.02×–19.17×`), and `4 MiB PUT C=64` (`31.75` vs `2.70 MB/s`, `0` vs `192` errors) with `3.10×` lower idle WS (`19.50` vs `60.49 MiB`) and `6.0×–7.7×` fewer client allocs. However, peak WS under `4 MiB C=64` was higher (`2,488` vs `1,210 MiB`) and ZAP `PutObject` currently allocates `~4×` payload bytes on the client. `64 KiB` and `4 MiB` GET both saturate ~1 Gbps (`100.5–103.7 MB/s`).
- **Event Bus (Suite B):** Hanzo PubSub wins `256 B C=1` (`1,004.0` vs `933.5 msg/s`, `1.08×`, lower p99/p99.9) and `4 KiB C=16` (`3,876.0` vs `2,708.9 msg/s`, `1.43×`), trails slightly at `4 KiB C=64` (`12,798.9` vs `13,560.4 msg/s`, `0.94×`, tighter CI and p99/p99.9), and uses less RAM/CPU. **At `256 B C=16` and `C=64`, Vanilla NATS leads** (`11,025.1` vs `5,589.0 msg/s`, `0.51×`; and `28,997.5` vs `17,769.0 msg/s`, `0.61×`), reflecting TLS 1.3 record framing / management overhead alongside Quasar consensus.

## Submitting Results

Open a PR against `hanzoai/benchmarks` with sanitized JSON (zero internal hostnames, private RFC1918 IPs, or secrets), pinned image digests, hardware specs, trial count, and CI method.
