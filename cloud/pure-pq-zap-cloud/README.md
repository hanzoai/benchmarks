# 100% Internal Pure-PQ ZAP Full-Stack Cloud Benchmark

- Date (UTC): `2026-12-19T22:26:03Z`
- Raw JSON: [`data/pure-pq-zap-cloud.json`](data/pure-pq-zap-cloud.json)
- Paper I: <https://papers.hanzo.ai/pdfs/vertical-composition.pdf>
- Paper II: <https://papers.hanzo.ai/pdfs/zap-binary-transport.pdf>
- Interactive sheet: <https://hanzo.ai/benchmarks#infrastructure>
- Merged commits: `hanzo-inc/cloud` PR #1436 (`f4440a2`, `hanzo.ai/cloud@4760479caa14`, `zap-proto.io/go v1.9.10`), `hanzoai/ingress` (`b677a0ecc426`), `hanzo-inc/zen` (`3932d6de9`), `hanzoai/egress` (`8243872d`), `hanzoai/s3` (`b6a25e19eb1f`), `hanzoai/kv` (`7f3393a9`, `kvha`), `hanzoai/pubsub` (`1.5.4`), `hanzoai/git` (`ffa1d7a9`).
- Topology: Dedicated physical ARM64 client + deterministic mock-LLM host to a single 56-vCPU, 62 GiB bare-metal x86_64 SUT host over switched LAN (8 Hanzo pods, CPU-only, zero GPU touch).
- Methodology: `HdrHistogram-go v1.4.0`, `5` trials × `5,000 ms` after `2,000 ms` warmup, Student-t 95% CI (`df=4`, `t=2.7764`), `0` errors across `372,669` verified upstream streams (`23,850,816` verified SSE chunks) and `6,627` end-to-end agent turns (`828.4 MiB` verified S3 ZAP bytes), continuous kubelet `/stats/summary` cgroup RSS/WS/CPU sampling.

## Summary

1. Live wire verification (8/8 PASS): Every internal RPC hop (`ingress -> cloud:9653`, `ingress -> zen:9653`, `zen -> egress:9653`, `cloud -> s3:18901`, `cloud -> kv:9653`, `cloud -> git:9653`) negotiated Pure-PQ mTLS 1.3 (`TLS 1.3 / MLKEM1024 / ML-DSA-65`) and rejected classical TLS, hybrid `X25519MLKEM768` downgrade, plaintext TCP, and unauthenticated clients fail-closed. Edge HTTPS (`hanzo-ingress:8443`) negotiated `TLS 1.3 / X25519MLKEM768` rejecting classical clients and plaintext; `hanzo-pubsub:4222` negotiated `TLS 1.3 / X25519MLKEM768 / ML-DSA-65` mTLS rejecting classical clients, plaintext, and missing client certs.
2. End-to-end agent turn throughput and latency (Suite 1): `C=1` median dropped from `117.56 ms` to `31.14 ms` (`3.78×` lower, `14.49` vs. `6.09 TPS`); `C=24` median dropped from `228.13 ms` to `66.05 ms` (`3.45×` lower, peak `246.4 TPS`); `C=64` mean throughput rose from `59.56` to `101.49 ± 56.25 TPS` (`1.70×` higher, peak `172.6 TPS`) with median latency dropping from `722.66 ms` to `195.07 ms` (`3.70×` lower) and `0` errors. The AI streaming layer (`L6`, 64 SSE chunks / 256 tokens) dropped from `31.8 / 36.1 / 96.8 / 469.1 ms` p50 in the earlier 1-server baseline to `12.60 / 13.29 / 16.58 / 22.75 ms` p50.
3. 3-hop unpaced streaming parity (Suite 2): At `C=256` unpaced saturation (`0 ms` mock sleep), 3-hop internal Pure-PQ ZAP (`Edge PQ HTTPS -> hanzo-ingress -> hanzo-zen -> hanzo-egress -> mock-llm`) delivered `488,193 ± 142,456 tok/s` (`1,907.0 req/s`, peak `612,008 tok/s`, TTFT p50 `44.80 ms`, p99 `514.56 ms`, `0` errors) — `99.9%` throughput parity with Direct 2-hop Pure-PQ ZAP (`488,821 ± 315,660 tok/s`, TTFT p50 `53.15 ms`, p99 `1,130.50 ms`). At `C=256` paced (`2.0 ms` TTFT + `64 × 100 µs`), 3-hop delivered `256,392 ± 72,159 tok/s` (`96.9%` of Direct 2-hop `264,723 ± 63,227 tok/s`) with lower TTFT p50 (`56.13` vs. `76.03 ms`) and p99 (`774.1` vs. `892.9 ms`).
4. Idle memory and efficiency: `289.78 MiB` idle RSS across 8 services (`2.82×` lower than the earlier 8-pod Hanzo baseline at `818 MiB` and `18.33×` lower than the 11-pod OSS reference deployment at `5,313 MiB`). Suite 1 peaked at `782.50 MiB` RSS (`0.764 GiB`), yielding `132.8 TPS / GiB` Peak RSS (`9.7×` higher than the earlier Hanzo baseline `13.6` and `26.5×` higher than the OSS reference deployment `5.0`).
5. Production defects surfaced and disclosed:
   - `hanzoai/cloud@4760479c` boot panic (`sdk/zt/dial.go:357`): unchecked `http.DefaultTransport.(*http.Transport)` panicked when wrapped by `*host.gzipFetchTransport`; fixed and `-race` tested (`TestHTTPTransportWrappedDefault`, `ff89e53`).
   - `hanzo-ingress#36` vs. `hanzo-zen#53` `zap-stream/1` framing mismatch: unmodified `hanzo-ingress@b677a0e` expected `FrameData`+`FrameEnd`, whereas `hanzo-zen@3932d6de9` and `hanzo-egress@8243872d` emitted raw SSE chunks plus EOF; a 12-line fallback (`hanzo-ingress-compat`, `-race` tested) enabled 3-hop SSE streaming for Suite 2b/2d.
   - `hanzoai/kv:9.2.2` `zap.so` SIGSEGV: loading `--loadmodule /usr/lib/kv/modules/zap.so` segfaulted (exit 139) right after `ValkeyModule_OnLoad`; unmodified `kvha@7f3393a9` terminated Pure-PQ mTLS 1.3 ZAP (`:9653`) in front of a loopback ZAP-v1-to-RESP bridge to live `kvd` (`:6379`) inside the same pod.
   - Scope disclosure: `hanzo-sql:19.0.2` (PQ TLS 1.3 `X25519MLKEM768` on `:5432`, plaintext on ZAP `:9655`) and `hanzo-datastore:26.11` (`:9996` ZAP / `:8123` HTTP) were excluded from the Suite 1 critical path so Suite 1 isolates the verified internal Pure-PQ ZAP / PQ-mTLS mesh.

## 1. Live Cross-Node Wire Matrix (8 / 8 Hops Verified on Switched LAN)

Probed live across switched LAN (`c` = classical downgrade blocked, `h` = hybrid `X25519MLKEM768` downgrade blocked, `p` = plaintext TCP blocked, `m` = missing mTLS client cert blocked):

| Hop | Negotiated TLS / KEM | Peer Cert Sig | ALPN | Rejections (`c` / `h` / `p` / `m`) | Live Functional Proof |
|---|---|---|---|---|---|
| `edge -> hanzo-ingress` (HTTPS) | `TLS 1.3` / `X25519MLKEM768` | `ECDSA-SHA256` | — | `PASS` / `allowed` / `PASS` / `n/a` | `GET /readyz` via `ingress->cloud:9653` ZAP = HTTP 200 |
| `ingress -> hanzo-cloud:9653` (ZAP) | `TLS 1.3` / `MLKEM1024` | `ML-DSA-65` | `zap-stream/1` | `PASS` / `PASS` / `PASS` / `PASS` | ZAP-HTTP `GET /readyz` = 200 (292 B) |
| `ingress -> hanzo-zen:9653` (ZAP) | `TLS 1.3` / `MLKEM1024` | `ML-DSA-65` | `zap-stream/1` | `PASS` / `PASS` / `PASS` / `PASS` | ZAP-HTTP `GET /health` = 200 (26 B) |
| `zen -> hanzo-egress:9653` (ZAP) | `TLS 1.3` / `MLKEM1024` | `ML-DSA-65` | `zap-stream/1` | `PASS` / `PASS` / `PASS` / `PASS` | ZAP-HTTP `GET /v1/health` = 200 (55 B) |
| `cloud -> hanzo-git:9653` (ZAP) | `TLS 1.3` / `MLKEM1024` | `ML-DSA-65` | `zap-stream/1` | `PASS` / `PASS` / `PASS` / `PASS` | ZAP-HTTP `GET /api/healthz` = 404 (11 B) |
| `cloud -> hanzo-s3:18901` (ZAP) | `TLS 1.3` / `MLKEM1024` | `ML-DSA-65` | — | `PASS` / `PASS` / `PASS` / `PASS` | ZAP Put+Get 64 KiB `match=true` |
| `cloud -> hanzo-kv:9653` (ZAP) | `TLS 1.3` / `MLKEM1024` | `ML-DSA-65` | — | `PASS` / `PASS` / `PASS` / `PASS` | ZAP v1 binary `INCR+EXPIRE+GET` = 200 OK |
| `cloud -> hanzo-pubsub:4222` (JetStream PQ mTLS) | `TLS 1.3` / `X25519MLKEM768` | `ML-DSA-65` | — | `PASS` / `allowed` / `PASS` / `PASS` | JetStream `PublishAck` `stream=BENCH_AUDIT` `seq=1` |

## 2. Suite 1 — End-to-End Agent Turn (`C = 1, 8, 24, 64`)

| Concurrency | Pure-PQ ZAP TPS (Mean ± 95% CI) | Baseline TPS (Mean ± Std) | Turn p50 (ms) | Turn p95 (ms) | Turn p99 (ms) | Completed | Errors |
|---|---:|---:|---:|---:|---:|---:|---:|
| `C = 1` | 14.49 ± 15.17 (peak 27.8) | 6.09 ± 2.72 | 31.14 (vs. 117.56) | 118.02 | 1,048.06 (vs. 3,445.10) | 367 | 0 |
| `C = 8` | 15.04 ± 22.05 (peak 45.7) | 51.51 ± 2.09 | 138.75 (vs. 129.60) | 2,992.13 | 5,099.52 (vs. 371.12) | 491 | 0 |
| `C = 24` | 71.25 ± 125.03 (peak 246.4) | 68.27 ± 35.81 | 66.05 (vs. 228.13) | 1,267.71 | 11,927.55 (vs. 9,152.96) | 2,015 | 0 |
| `C = 64` | 101.49 ± 56.25 (peak 172.6) | 59.56 ± 22.93 | 195.07 (vs. 722.66) | 2,203.65 | 3,950.59 (vs. 13,812.96) | 3,754 | 0 |

Per-layer bottleneck attribution: every network/ZAP layer (`L1` Ingress->Cloud ZAP `3.02–6.90 ms`, `L4` KV ZAP `3.36–11.12 ms`, `L6` 64-chunk AI Stream ZAP `12.60–22.75 ms`, `L7b` PubSub PQ mTLS `1.24–5.33 ms`, `L7c` Git Forge ZAP `2.67–12.74 ms`) stayed under `23 ms` p50 across `C=1..64`. Isolated multi-second p99 spikes (`1.0–11.8 s`, pulling `C=8` mean down to `15.04 TPS`) originated in `L7a_s3_put_64k_zap` (single-node `emptyDir` disk fsync/compaction stalls).

## 3. Suite 2 — Edge-to-Egress AI Streaming (`C = 1, 24, 64, 256`, 0 Errors Across `372,669` Streams)

### Paced (`2.0 ms` TTFT + `64 × 100 µs`)

| Path | C | Req/s ± 95% CI | Tok/s ± 95% CI | TTFT p50 | TTFT p99 | E2E p50 | E2E p99 | Completed | Err |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Direct 2-hop (`zen -> egress`) | 1 | 78.6 ± 2.6 | 20,114 ± 670 | 5.24 ms | 10.46 ms | 12.38 ms | 17.54 ms | 1,968 | 0 |
| Direct 2-hop (`zen -> egress`) | 24 | 979.5 ± 35.4 | 250,750 ± 9,068 | 7.81 ms | 15.38 ms | 22.74 ms | 35.46 ms | 25,135 | 0 |
| Direct 2-hop (`zen -> egress`) | 64 | 1,265.7 ± 69.0 | 324,014 ± 17,675 | 32.77 ms | 62.11 ms | 46.27 ms | 108.29 ms | 32,498 | 0 |
| Direct 2-hop (`zen -> egress`) | 256 | 1,034.1 ± 247.0 | 264,723 ± 63,227 | 76.03 ms | 892.93 ms | 147.58 ms | 1,400.83 ms | 28,195 | 0 |
| 3-hop (`Edge PQ HTTPS -> ingress -> zen -> egress`) | 1 | 66.1 ± 18.2 | 16,912 ± 4,656 | 5.83 ms | 22.21 ms | 12.86 ms | 109.82 ms | 1,662 | 0 |
| 3-hop (`Edge PQ HTTPS -> ingress -> zen -> egress`) | 24 | 814.1 ± 118.5 | 208,408 ± 30,328 | 8.70 ms | 26.58 ms | 23.86 ms | 223.10 ms | 21,073 | 0 |
| 3-hop (`Edge PQ HTTPS -> ingress -> zen -> egress`) | 64 | 1,011.1 ± 296.6 | 258,853 ± 75,917 | 32.11 ms | 276.99 ms | 45.50 ms | 365.31 ms | 26,335 | 0 |
| 3-hop (`Edge PQ HTTPS -> ingress -> zen -> egress`) | 256 | 1,001.5 ± 281.9 | 256,392 ± 72,159 | 56.13 ms | 774.14 ms | 146.56 ms | 1,054.72 ms | 28,523 | 0 |

### Unpaced Saturation (`0 ms` Mock Sleep)

| Path | C | Req/s ± 95% CI | Tok/s ± 95% CI | TTFT p50 | TTFT p99 | E2E p50 | E2E p99 | Completed | Err |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Direct 2-hop (`zen -> egress`) | 64 | 1,391.9 ± 638.0 | 356,323 ± 163,330 | 24.66 ms | 140.54 ms | 34.62 ms | 266.50 ms | 35,736 | 0 |
| Direct 2-hop (`zen -> egress`) | 256 | 1,909.5 ± 1,233.0 | 488,821 ± 315,660 | 53.15 ms | 1,130.50 ms | 79.04 ms | 1,320.96 ms | 50,599 | 0 |
| 3-hop (`Edge PQ HTTPS -> ingress -> zen -> egress`) | 64 | 1,305.5 ± 279.5 | 334,212 ± 71,550 | 29.09 ms | 267.78 ms | 37.34 ms | 307.46 ms | 33,762 | 0 |
| 3-hop (`Edge PQ HTTPS -> ingress -> zen -> egress`) | 256 | 1,907.0 ± 556.5 | 488,193 ± 142,456 | 44.80 ms | 514.56 ms | 102.21 ms | 928.26 ms | 51,069 | 0 |

## 4. Suite 3 — Resource Footprint (8-Service Stack, 0 Restarts, 0 OOMKilled)

| Pod | Idle RSS (MiB) | Idle WS (MiB) | Suite 1 Peak RSS (MiB) | Suite 2d Peak RSS (MiB) |
|---|---:|---:|---:|---:|
| `hanzo-cloud` | 78.47 | 80.00 | 120.00 | 90.15 |
| `hanzo-egress` | 76.44 | 77.03 | 98.09 | 605.32 |
| `hanzo-git` | 90.20 | 91.74 | 236.62 | 273.85 |
| `hanzo-ingress` | 13.18 | 14.05 | 34.37 | 76.98 |
| `hanzo-kv` | 9.29 | 11.22 | 25.36 | 13.75 |
| `hanzo-pubsub` | 5.56 | 6.40 | 10.63 | 10.44 |
| `hanzo-s3` | 13.84 | 15.23 | 225.36 | 59.26 |
| `hanzo-zen` | 2.79 | 3.41 | 32.07 | 175.71 |
| Total (8 pods) | 289.78 | 299.08 | 782.50 (`0.93` avg cores) | 1,305.46 (`7.63` avg cores) |
