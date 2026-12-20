# Cross-Host Data-Plane Benchmark: Object Store (S3 vs. MinIO) & Event Bus (PubSub vs. NATS)

Real cross-host switched Ethernet LAN (`1 Gbps` class) benchmark comparing **Hanzo S3 (`v1.0.50`, Pure-PQ mTLS 1.3 ZAP)** vs. **MinIO (`RELEASE.2026-12-14`, HTTP/1.1 TLS 1.3)** and **Hanzo PubSub (`v1.5.3`, Quasar PQ Consensus + Pure-PQ mTLS 1.3)** vs. **Vanilla NATS JetStream (`v2.15.4`, TLS 1.3 mTLS)**.

- **Interactive Benchmark Sheet:** <https://hanzo.ai/benchmarks#infrastructure>
- **Paper V (Cloud Data Services):** <https://papers.hanzo.ai/pdfs/cloud-data-services.pdf>
- **Committed Datasets:**
  - [`data/sota-dataplane-s3-pubsub.json`](data/sota-dataplane-s3-pubsub.json) (`2026-12-19`, initial `4 × 2.5 s` S3 + `5 × 2.5 s` PubSub run)
  - [`data/paper-exp-s3-rerun.json`](data/paper-exp-s3-rerun.json) (`2026-12-20T04:54:24Z`, `10 × 20 s` RCBD S3 PUT rerun — Paper V baseline, `SHA-256: 74680a8131a5e421408c7ed71a0ce9e962ec2e5b1b6b30dbfc8f60458e84656f`)
  - [`data/paper-exp-s3-optimized.json`](data/paper-exp-s3-optimized.json) (`2026-12-20T10:10:29Z`, `hanzoai/s3#89` `abecf3bb` optimization receipts — local 17-cell before/after + cross-host 14-cell `n=3` read/metadata vs. MinIO, `SHA-256: 96de1f2f8a86869e19017724fe7303527eec83d98673d68a1ebbd116924541e4`)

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

- **Paper V RCBD S3 PUT Baseline (`10 × 20 s`, `v1.0.50`, `paper-exp-s3-rerun.json`):** Re-measuring the 7 high-variance PUT cells with `10` randomized blocks × `20 s` tightened CI95 half-widths from `32%–318%` down to `1.4%–13.4%` with `0` errors across all 140 trials:
  - `C=1` small/medium PUT: Hanzo S3 Pure-PQ ZAP leads MinIO HTTPS by **`2.78×`** at `4 KiB` (`186.8` vs. `67.1 ops/s`, p50 `4.27` vs. `14.03 ms`) and **`2.47×`** at `64 KiB` (`162.9` vs. `65.9 ops/s`, p50 `5.18` vs. `14.37 ms`).
  - `C=16, 64` single-conn small/medium PUT: MinIO leads **`1.95×`** at `4 KiB C=16` (`598.4` vs. `306.4 ops/s`, `0.51×`) and **`2.89×`** at `64 KiB C=64` (`1,053.7` vs. `364.9 ops/s`, `0.35×`), reversing the earlier short-trial estimates because `v1.0.50` `object.DialPurePQ` multiplexed all goroutines over a single TCP connection vs. MinIO's 256-connection HTTP pool.
  - `4 MiB` PUT (`C=1, 16, 64`): Statistical wire-rate ties (`0.99×–1.04×`, ~`100 MB/s` on 1 Gbps LAN, `0` errors on both SUTs, reversing the earlier 192-error outlier).
- **`hanzoai/s3#89` (`abecf3bb`) Optimization Receipts (`paper-exp-s3-optimized.json`):**
  - Local Pure-PQ mTLS 1.3 ZAP (`:18901`, 17 cells, real disk + IAM, `0` errors): **`5.34×–15.90×` PUT speedup** (`4 KiB PUT C=1`: `330 → 1,763 ops/s` `5.34×`; `4 KiB PUT C=16`: `290.5 → 4,619 ops/s` `15.90×`; `64 KiB PUT C=64`: `980 → 7,433 ops/s` `7.59×`), **`6.05×–8.83×` GET speedup** (`4 KiB GET C=64`: `9,415 → 83,163 ops/s`), **`3.53×–6.61×` STAT**, **`9.61×–12.48×` LIST**.
  - Cross-host switched LAN (`n=3` paired blocks vs. MinIO HTTPS, `0` errors on all 14 read/metadata cells): **`2.52×`** `4 KiB GET C=64` (`16,991.9` vs. `6,738.1 ops/s`, p50 `3.68` vs. `8.43 ms`), **`8.33×`** `LIST C=16` (`3,215.0` vs. `386.1 ops/s`), **`1.91×`** `STAT C=64` (`18,241.6` vs. `9,541.4 ops/s`), `1.53×–1.54×` `C=1` GET/STAT/LIST, and 1 Gbps wire-rate parity on `64 KiB`/`4 MiB` GET (`0.95×–1.06×`). Full `10×20 s` cross-host heavy-disk PUT churn was halted after Round 2 + Round 3 Hanzo due to SUT disk writeback stalls near the 85% disk ceiling (`0` Hanzo errors vs. `62` MinIO timeouts on `4 MiB PUT C=64`).
- **Initial `4 × 2.5 s` Run (`sota-dataplane-s3-pubsub.json`):** Retained unaltered for provenance (`19.50` vs. `60.49 MiB` idle WS, `2,488` vs. `1,210 MiB` peak WS, `6.0×–7.7×` fewer client allocs).
- **Event Bus (Suite B):** Hanzo PubSub wins `256 B C=1` (`1,004.0` vs. `933.5 msg/s`, `1.08×`, lower p99/p99.9) and `4 KiB C=16` (`3,876.0` vs. `2,708.9 msg/s`, `1.43×`), trails slightly at `4 KiB C=64` (`12,798.9` vs. `13,560.4 msg/s`, `0.94×`, tighter CI and p99/p99.9), and uses less RAM/CPU. **At `256 B C=16` and `C=64`, Vanilla NATS leads** (`11,025.1` vs. `5,589.0 msg/s`, `0.51×`; and `28,997.5` vs. `17,769.0 msg/s`, `0.61×`), reflecting TLS 1.3 record framing / management overhead alongside Quasar consensus.

## Submitting Results

Open a PR against `hanzoai/benchmarks` with sanitized JSON (zero internal hostnames, private RFC1918 IPs, or secrets), pinned image digests, hardware specs, trial count, and CI method.
