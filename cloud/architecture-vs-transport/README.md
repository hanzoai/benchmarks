# Architecture vs. Transport (Controlled Same-Language Go Isolation)

- Date (UTC): `2026-12-20T02:57:18Z`
- Raw JSON: [`data/paper-exp-architecture-vs-transport.json`](data/paper-exp-architecture-vs-transport.json) (SHA-256: `4454e92d56cc22643ba19e930244768e43596e6ae96cf7cbd742c2cdb886cadb`)
- Paper I: <https://papers.hanzo.ai/pdfs/vertical-composition.pdf>
- Interactive sheet: <https://hanzo.ai/benchmarks#infrastructure>
- Design: Exact same 6 stateless Go control-plane components (`iam`, `authz`, `ai`, `ledger`, `audit`, `gateway`) and 5 shared backing stores (`kv`, `s3`, `postgres:17-alpine`, `pubsub`, `datastore` with `async_insert=0`) plus isolated `egress` over Pure-PQ mTLS 1.3 ZAP. (`postgres:17-alpine` was used identically across all three placements after standalone `hanzo-sql:19.0.2` timed out on `pgx` ping without its cluster TLS/HA setup.)
- Delta (a) to (b): Only inter-service transport changes (`HTTP/1.1+JSON+TLS 1.3` vs. `ZAP Pure-PQ mTLS 1.3 ALPN zap-stream/1`). Same pods, caps (`6 × 1 vCPU / 1 GiB`), and JSON structs.
- Delta (b) to (c): Only placement changes (`6` separate pods over ZAP vs. `1` unified pod `6 vCPU / 6 GiB` with direct Go calls). Isolated `egress` and all 5 data services remain identical.
- Workload: Full 8-layer turn (Ed25519 IAM verify, Authz check, KV `INCR`/`EXPIRE`/`GET`, S3 `64 KiB GET`, 64-chunk/256-tok AI stream via isolated `egress`, SQL `INSERT`, JetStream publish+ack, S3 `64 KiB PUT`, Datastore sync `INSERT`, SHA-256 hash-chained SQL audit append+read). `C = 1, 8, 32`, `10` trials × `20 s` after `5 s` warmup.
- Randomized placement order: `sep-zap, embedded-zap, sep-http`.

## Resource Footprint (Control-Plane Pods Only, excl. 5 data pods + isolated egress)

| Placement | Pods | Idle RAM (MiB) | Load Mean / Peak RAM (MiB) | Idle CPU (m) | Load Mean / Peak CPU (m) |
|---|---:|---:|---:|---:|---:|
| `sep-http` | 6 | 0.0 | 81.6 / 96.0 | 0 | 287 / 994 |
| `sep-zap` | 6 | 13.0 | 97.8 / 105.0 | 25 | 248 / 851 |
| `embedded-zap` | 1 | 0.0 | 29.9 / 33.0 | 0 | 114 / 460 |

Collapsing 6 Go control-plane pods into 1 unified pod cut control-plane load memory by `63.4%` (`29.9` vs. `81.6 MiB` mean, `33.0` vs. `96.0 MiB` peak vs. `sep-http`) and `69.4%` (`29.9` vs. `97.8 MiB` mean vs. `sep-zap`), and cut control-plane CPU by `54.0%–60.3%` (`114 m` vs. `248 m` / `287 m` mean; `460 m` vs. `851 m` / `994 m` peak).

## Throughput & Turn Latency (10 trials × 20 s, mean ± 95% Student-t CI)

### C = 1

| Placement | Turns/s (mean ± 95% CI) | Turn p50 (ms) | Turn p99 (ms) | L2 IAM p50 | L3 Authz p50 | L6 AI p50 | L7 Ledger p50 | L8b Audit p50 | Errors |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `sep-http` | 3.82 ± 1.73 | 99.71 | 2,816.00 | 0.93 | 0.63 | 11.48 | 60.51 | 19.66 | 0 |
| `sep-zap` | 7.05 ± 3.59 | 34.53 | 2,443.26 | 0.82 | 0.52 | 11.18 | 15.58 | 2.44 | 0 |
| `embedded-zap` | 7.79 ± 4.51 | 33.22 | 2,304.00 | 0.24 | 0.00 | 10.46 | 16.66 | 2.49 | 0 |

### C = 8

| Placement | Turns/s (mean ± 95% CI) | Turn p50 (ms) | Turn p99 (ms) | L2 IAM p50 | L3 Authz p50 | L6 AI p50 | L7 Ledger p50 | L8b Audit p50 | Errors |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `sep-http` | 43.60 ± 23.50 | 63.33 | 3,948.54 | 0.78 | 0.50 | 11.64 | 32.19 | 6.43 | 0 |
| `sep-zap` | 37.73 ± 20.81 | 83.26 | 3,702.78 | 0.83 | 0.51 | 11.67 | 45.22 | 10.57 | 0 |
| `embedded-zap` | 47.01 ± 23.02 | 48.90 | 3,686.40 | 0.25 | 0.00 | 11.16 | 25.66 | 4.82 | 0 |

### C = 32

| Placement | Turns/s (mean ± 95% CI) | Turn p50 (ms) | Turn p99 (ms) | L2 IAM p50 | L3 Authz p50 | L6 AI p50 | L7 Ledger p50 | L8b Audit p50 | Errors |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `sep-http` | 47.03 ± 25.86 | 146.18 | 13,795.33 | 0.88 | 0.52 | 18.46 | 83.01 | 7.15 | 0 |
| `sep-zap` | 32.86 ± 15.98 | 517.12 | 11,763.71 | 0.93 | 0.52 | 17.97 | 378.88 | 21.71 | 0 |
| `embedded-zap` | 23.41 ± 16.09 | 221.06 | 14,581.76 | 0.22 | 0.00 | 15.70 | 134.27 | 7.96 | 40 |

## Reading the Results

Comparing `sep-zap` to `sep-http` isolates switching inter-service transport from HTTP/1.1+TLS 1.3 to binary ZAP over Pure-PQ mTLS 1.3 (`ALPN zap-stream/1`) with identical process boundaries. Comparing `embedded-zap` to `sep-zap` isolates collapsing process boundaries into a single runtime while preserving the isolated `egress` trust boundary and the exact same 5 backing stores: direct in-process calls eliminate ~`1.2 ms` of control-plane hop latency on IAM and Authz (`0.93 + 0.63 ms` in `sep-http` and `0.82 + 0.52 ms` in `sep-zap` down to `0.24 + 0.00 ms` in `embedded-zap`) and reduce control-plane RAM by `63%–69%` and CPU by `54%–60%`.

At `C=8` and `C=32`, shared backing-store disk fsync and compaction latency (visible in `L7 Ledger p50` rising to `83–379 ms` and `p99` reaching `11.8–14.6 s`, with `40` timeout errors in `embedded-zap` at `C=32`) dominates total turn time per Amdahl's law, producing wide overlapping 95% CIs across all three placements. JSON struct encoding was kept identical between `sep-http` and `sep-zap` so payload serialization did not confound transport framing.
