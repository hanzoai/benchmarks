# FrameEnd Ablation (6-Step Gateway Isolation)

- Date (UTC): `2026-12-19T21:40:38Z`
- Raw JSON: [`data/paper-exp-frameend-ablation.json`](data/paper-exp-frameend-ablation.json) (SHA-256: `4be82050b0ad7a10aace20fded9dcc0ba276b404d378e3598073ef78b07d30f4`)
- Paper IV: <https://papers.hanzo.ai/pdfs/llm-stream-serving.pdf>
- Interactive sheet: <https://hanzo.ai/benchmarks#infrastructure>
- Topology: Load generator and mock HTTPS LLM on ARM64 physical host; SUT (`zen` 3 vCPU / 3 GiB + `egress` 1 vCPU / 1 GiB, total 4 vCPU / 4 GiB) on x86_64 physical host over switched LAN.
- Workload: Deterministic paced stream (`2.0 ms` TTFT + `64 × 100 µs`, `256` tokens), `C = 1, 64, 256`, `10` trials × `20 s` after `5 s` warmup, randomized config and concurrency order (`seed=20261219`), Student-t 95% CI (`df=9`, `t=2.2622`).
- Inbound kept constant: HTTP/1.1 SSE into `zen` for all 6 configs so only `zen -> egress -> mock` changes are measured.
- Harness note: Uses real `egress.New` + `relay.go` + `serve.go` + `pq_tls.go` with in-memory `Secrets` and `inflight=1024` so `C=64` and `C=256` are not masked by `429` concurrency caps (see [`../egress-production/README.md`](../egress-production/README.md) for unmodified `cmd/egress`).
- Randomized execution order: `c2_frameend_only, c1_original, c4_http_pool, c6_complete, c3_mux_zap, c5_buf_pool`.

## What Changed Between Configurations

| Config | `zen` commit | `egress` commit | `zap-proto.io/go` | Delta from previous |
|---|---|---|---|---|
| `c1_original` | `2f2447e` | `9cda770` | `v1.9.8` | Baseline before FrameEnd drain, ALPN `zap-stream/1` mux, outbound HTTP pool tuning, buffer pooling, TLS config caching, and `TCP_NODELAY`. |
| `c2_frameend_only` | `2f2447e+frameend` | `9cda770` | `v1.9.8` | Adds only `io.Copy(io.Discard, io.LimitReader(resp.Body, 4096))` when `ended==true` in `proxy.go` and `sse.go`. Pool remains default `maxIdleConns=32`; outbound HTTP pool remains `MaxIdleConnsPerHost=2`. |
| `c3_mux_zap` | `3932d6d(no-bufpool,no-tlscache)` | `8243872(no-httppool,no-bufpool)` | `v1.9.10` | Upgrades `zap-proto.io/go` `v1.9.8 -> v1.9.10` and enables ALPN `zap-stream/1` striped multiplexed Pure-PQ mTLS 1.3 connections (unpooled req/copy/open buffers, uncached TLS reload, default outbound HTTP pool). |
| `c4_http_pool` | `3932d6d(no-bufpool,no-tlscache)` | `8243872(no-bufpool)` | `v1.9.10` | Adds `egress/serve.go` outbound `http.Transport` tuning: `MaxIdleConns=1024`, `MaxIdleConnsPerHost=1024`, `MaxConnsPerHost=0`, `DisableCompression=true`, 64 KiB read/write buffers. |
| `c5_buf_pool` | `3932d6d(no-tlscache)` | `8243872` | `v1.9.10` | Adds `sync.Pool` reuse for `zen` `bufio.Reader` (`64 -> 16 KiB`), `zen` request frame buffer (`zapReqBufPool`), and `egress` 32 KiB streaming copy buffer (`relayCopyBufPool`). |
| `c6_complete` | `3932d6d` | `8243872` | `v1.9.10` | Exact merged commits: adds stat-based `cachedPQTLS`, `TCP_NODELAY`, legacy fallback `maxIdleConns=512`, and stale-connection reconnect. |

## Closed-Loop Results (10 trials × 20 s, mean ± 95% Student-t CI)

### C = 1

| Config | Req/s (mean ± 95% CI) | Tok/s (mean ± 95% CI) | TTFT p50 (ms) | TTFT p99 (ms) | PQ HS/req (egress) | HTTPS HS/req (mock) | Errors |
|---|---:|---:|---:|---:|---:|---:|---:|
| `c1_original` | 58.1 ± 2.4 | 14,863 ± 604 | 9.37 | 18.02 | 1.0000 | 0.0000 | 0 |
| `c2_frameend_only` | 77.8 ± 5.3 | 19,922 ± 1,351 | 4.78 | 10.41 | 0.0000 | 0.0000 | 0 |
| `c3_mux_zap` | 83.1 ± 2.9 | 21,273 ± 745 | 4.63 | 10.14 | 0.0000 | 0.0000 | 0 |
| `c4_http_pool` | 86.1 ± 0.9 | 22,030 ± 233 | 4.60 | 6.71 | 0.0000 | 0.0000 | 0 |
| `c5_buf_pool` | 82.9 ± 3.0 | 21,212 ± 776 | 4.61 | 10.13 | 0.0000 | 0.0000 | 0 |
| `c6_complete` | 84.0 ± 3.0 | 21,501 ± 769 | 4.62 | 8.68 | 0.0000 | 0.0000 | 0 |

### C = 64

| Config | Req/s (mean ± 95% CI) | Tok/s (mean ± 95% CI) | TTFT p50 (ms) | TTFT p99 (ms) | PQ HS/req (egress) | HTTPS HS/req (mock) | Errors |
|---|---:|---:|---:|---:|---:|---:|---:|
| `c1_original` | 328.6 ± 15.5 | 84,116 ± 3,963 | 182.78 | 300.03 | 1.0000 | 0.1330 | 0 |
| `c2_frameend_only` | 1,057.2 ± 47.0 | 270,655 ± 12,034 | 26.56 | 177.66 | 0.0229 | 0.7459 | 0 |
| `c3_mux_zap` | 1,054.9 ± 15.6 | 270,051 ± 4,005 | 30.86 | 121.79 | 0.0000 | 0.7687 | 0 |
| `c4_http_pool` | 1,769.3 ± 64.4 | 452,944 ± 16,494 | 13.94 | 61.89 | 0.0000 | 0.0000 | 0 |
| `c5_buf_pool` | 1,822.1 ± 25.7 | 466,454 ± 6,571 | 14.76 | 57.70 | 0.0000 | 0.0000 | 0 |
| `c6_complete` | 1,841.8 ± 20.7 | 471,490 ± 5,305 | 13.68 | 58.69 | 0.0000 | 0.0000 | 0 |

### C = 256

| Config | Req/s (mean ± 95% CI) | Tok/s (mean ± 95% CI) | TTFT p50 (ms) | TTFT p99 (ms) | PQ HS/req (egress) | HTTPS HS/req (mock) | Errors |
|---|---:|---:|---:|---:|---:|---:|---:|
| `c1_original` | 339.3 ± 4.7 | 86,863 ± 1,206 | 737.79 | 877.05 | 1.0000 | 0.2265 | 0 |
| `c2_frameend_only` | 940.7 ± 29.8 | 240,828 ± 7,628 | 84.35 | 3,803.14 | 0.0701 | 0.7727 | 0 |
| `c3_mux_zap` | 1,090.5 ± 9.3 | 279,164 ± 2,368 | 197.50 | 391.17 | 0.0000 | 0.8980 | 0 |
| `c4_http_pool` | 2,551.0 ± 111.5 | 653,068 ± 28,533 | 75.26 | 166.27 | 0.0000 | 0.0000 | 0 |
| `c5_buf_pool` | 2,367.8 ± 145.8 | 606,156 ± 37,323 | 81.60 | 170.50 | 0.0000 | 0.0000 | 0 |
| `c6_complete` | 2,392.8 ± 108.1 | 612,545 ± 27,667 | 81.53 | 168.06 | 0.0000 | 0.0000 | 0 |

## Open-Loop Coordinated-Omission Check (`c6_complete`, 1,000 req/s target)

- Achieved: `999.5 ± 0.0` req/s (`0` errors).
- TTFT raw p50 / p99: `5.30 / 98.43 ms`.
- TTFT CO-corrected p50 / p99: `4.96 / 112.89 ms`.

## Reading the Results

Read each step against the row above it. `c2_frameend_only` isolates the `FrameEnd` drain alone, eliminating the per-stream teardown triggered at `[DONE]` when `watch.Done()` fires and cutting egress PQ handshakes per request from `1.0000` to `0.0000` at `C=1` (`0.0229` at `C=64`, `0.0701` at `C=256`). `c3_mux_zap` isolates persistent multiplexed ZAP (`ALPN zap-stream/1`), eliminating `zaphttp`'s 32-connection pool ceiling and driving `C=256` egress PQ handshakes to `0.0000` while dropping `C=256` TTFT p99 from `3,803.14 ms` to `391.17 ms`. `c4_http_pool` isolates outbound `http.Transport` pool tuning (`MaxIdleConnsPerHost` from `2` to `1024`), eliminating mock HTTPS handshakes per request (`0.8980 -> 0.0000`) and lifting `C=256` throughput from `279.2k` to `653.1k tok/s`. `c5_buf_pool` and `c6_complete` show overlapping 95% confidence intervals with `c4_http_pool` at `C=256` (`606.2k` and `612.5k tok/s`); flat or slightly lower steps remain in place without adjustment.
