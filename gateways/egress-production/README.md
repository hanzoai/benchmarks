# Production Egress Binary vs. Relay Harness

- Date (UTC): `2026-12-19T23:26:49Z`
- Raw JSON: [`data/paper-exp-egress-production.json`](data/paper-exp-egress-production.json) (SHA-256: `c1ca975d4581b02ae211b74ead90abf806510e8a70b05c53145331367835a3cb`)
- Paper III: <https://papers.hanzo.ai/pdfs/credential-isolation.pdf>
- Paper IV: <https://papers.hanzo.ai/pdfs/llm-stream-serving.pdf>
- Interactive sheet: <https://hanzo.ai/benchmarks#infrastructure>
- Binary: Unmodified `hanzoai/egress@8243872d` (`cmd/egress`), matching `oci.hanzo.ai/hanzoai/egress:sha-8243872d@sha256:a997686707e695395f5821c6ed7884ae56a6dee270339d4c1a4c490682c7b9a3`.
- Security posture (real binary): `mlockall` (`CAP_IPC_LOCK` only, `drop: [ALL]`), `readOnlyRootFilesystem: true`, `CREDENTIALS_DIRECTORY` (`age1pq1...` identity), Pure-PQ mTLS 1.3 (`ML-KEM-1024 + ML-DSA-65`, ALPN `zap-stream/1`), ES256 JWKS verification, `zap+pq://` KMS/IAM/JWKS.
- Workload: `2.0 ms` TTFT + `64 × 100 µs` (`256` tokens), `C = 1, 64, 256`, `10` trials × `20 s` after `5 s` warmup, `4 vCPU / 4 GiB` SUT cap, randomized order.
- Disclosure: `EGRESS_RPM` was raised from default `600` (`10 req/s`) to `10,000,000` so steady-state handler throughput and unmodified concurrency caps (`inflight=512`, `inflightOrg=64`, `inflightWho=16`) are measured rather than the per-minute quota. The bench-only policy route targets the mock HTTPS provider inside the isolated bench namespace.

## Results Comparison (10 trials × 20 s, mean ± 95% Student-t CI)

### C = 1

| Arm | Req/s (mean ± 95% CI) | Tok/s (mean ± 95% CI) | TTFT p50 (ms) | TTFT p99 (ms) | Errors (429/other) | Peak Mem (MiB) |
|---|---:|---:|---:|---:|---:|---:|
| `real_egress_route_single_principal` | 87.2 ± 2.5 | 22,325 ± 628 | 4.18 | 6.05 | 0 (0 HTTP 429) | 121.0 |
| `real_egress_route_multi_principal` | 87.1 ± 3.2 | 22,299 ± 819 | 4.21 | 6.50 | 0 (0 HTTP 429) | 230.0 |
| `real_egress_relay_multi_principal` | 75.7 ± 2.6 | 19,381 ± 677 | 5.89 | 8.79 | 0 (0 HTTP 429) | 248.0 |
| `relay_harness` | 91.2 ± 0.2 | 23,342 ± 51 | 3.88 | 5.47 | 0 (0 HTTP 429) | 81.0 |

### C = 64

| Arm | Req/s (mean ± 95% CI) | Tok/s (mean ± 95% CI) | TTFT p50 (ms) | TTFT p99 (ms) | Errors (429/other) | Peak Mem (MiB) |
|---|---:|---:|---:|---:|---:|---:|
| `real_egress_route_single_principal` | 1,301.8 ± 29.8 | 333,257 ± 7,623 | 8.22 | 27.09 | 2,048,927 (2,048,927 HTTP 429) | 121.0 |
| `real_egress_route_multi_principal` | 2,795.5 ± 133.4 | 715,638 ± 34,161 | 11.91 | 41.09 | 0 (0 HTTP 429) | 230.0 |
| `real_egress_relay_multi_principal` | 2,075.3 ± 15.8 | 531,279 ± 4,054 | 19.14 | 55.77 | 0 (0 HTTP 429) | 248.0 |
| `relay_harness` | 2,980.0 ± 135.4 | 762,892 ± 34,674 | 6.78 | 17.14 | 0 (0 HTTP 429) | 81.0 |

### C = 256

| Arm | Req/s (mean ± 95% CI) | Tok/s (mean ± 95% CI) | TTFT p50 (ms) | TTFT p99 (ms) | Errors (429/other) | Peak Mem (MiB) |
|---|---:|---:|---:|---:|---:|---:|
| `real_egress_route_single_principal` | 904.0 ± 12.9 | 231,434 ± 3,312 | 23.58 | 61.22 | 2,891,506 (2,891,506 HTTP 429) | 121.0 |
| `real_egress_route_multi_principal` | 3,331.1 ± 26.4 | 852,764 ± 6,747 | 47.42 | 194.05 | 0 (0 HTTP 429) | 230.0 |
| `real_egress_relay_multi_principal` | 2,259.9 ± 91.1 | 578,539 ± 23,325 | 75.97 | 231.94 | 0 (0 HTTP 429) | 248.0 |
| `relay_harness` | 3,580.8 ± 117.1 | 916,692 ± 29,984 | 44.13 | 171.26 | 0 (0 HTTP 429) | 81.0 |

## Reading the Results

Comparing `relay_harness` against the three unmodified `cmd/egress` arms separates three production costs absent from the relay harness:

1. Per-principal concurrency cap (`inflightWho=16`, `inflightOrg=64`): `real_egress_route_single_principal` triggers HTTP 429 once more than 16 concurrent streams share one identity, showing why a single-service token cannot drive `C=64` or `C=256` on one replica without raising the cap or distributing principals.
2. Policy-route enforcement overhead (`real_egress_route_multi_principal`): Adds ES256 JWT verification, declarative route matching, HTTPS upstream TLS 1.3, line-by-line response secret scrubbing, `mlockall`, and structured JSON audit logging while caching the PQ-age-decrypted secret (`SecretTTL=5m`). At `C=256`, unmodified `/v1/route/` reached `852.8k ± 6.7k tok/s` (`93.0%` parity with the `916.7k tok/s` relay harness, `0` errors) at `230.0 MiB` peak memory vs. `81.0 MiB` for the relay harness.
3. Uncached custody lookup (`real_egress_relay_multi_principal`): `/v1/relay` performs zero secret caching by design (`custody.resolve` executes 2 KMS calls plus PQ-age decryption per request), reaching `578.5k ± 23.3k tok/s` at `C=256` (`63.1%` of the relay harness), measuring the latency and throughput cost of per-call rotation semantics.

Mock KMS/IAM total hits across the experiment: `jwks_hits=7`, `kms_hits=1,815,017`, `kms_404=907,506`, `token_hits=1`.
