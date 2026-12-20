# Hanzo Egress Turbo (`@dd0bc7c`, 100% Pure-PQ) vs. Centaur `iron-proxy` (`1900m / 1280Mi` Parity)

- **Date (UTC):** `2026-12-20T08:42:56Z`
- **Dataset:** [`data/hanzo-egress-turbo-vs-centaur.json`](data/hanzo-egress-turbo-vs-centaur.json) (`SHA-256: 11a8711d270eeb451d3f4c08fe2a76c7e9cb4871aee49c0f4444f0b3feea611b`)
- **Binaries:** Unmodified merged `hanzoai/egress@dd0bc7c` (PR `#12`, static `CGO_ENABLED=0`) + `hanzoai/ingress@e755b8c` (PR `#38`).
- **Interactive Sheet:** <https://hanzo.ai/benchmarks#infrastructure>
- **Paper III (Credential Isolation):** <https://papers.hanzo.ai/pdfs/credential-isolation.pdf>
- **Paper IV (LLM Stream Serving):** <https://papers.hanzo.ai/pdfs/llm-stream-serving.pdf>

## Summary

At exact 1:1 `1900m / 1280Mi` resource parity on the same switched-LAN x86_64 SUT host (`HdrHistogram-go v1.4.0`, `5 × 5,000 ms` trials after `2,000 ms` warmup, Student-t 95% CI, `256` tokens/stream):

- **Unpaced saturation `C=256`:** `1,503,484 ± 151,312 tok/s` (`5,873.0 req/s`, `0` errors across `149,225` streams) — **`1.70×` (+70.0%) faster** than Centaur `iron-proxy` (`884,447 tok/s`) and **`2.99×` (+198.6%) faster** than prior `hanzo-egress@570620a` (`503,534 tok/s`).
- **Unpaced saturation `C=64`:** `1,405,579 ± 75,258 tok/s` (`5,490.5 req/s`, `0` errors) — **`1.75×` (+75.4%) faster** than Centaur (`801,353 tok/s`) and **`2.90×` faster** than prior `@570620a` (`484,383 tok/s`).
- **Paced streaming `C=256` (`2.0 ms` TTFT + `64 × 100 µs`):** `830,698 ± 23,448 tok/s` (`3,244.9 req/s`, `0` errors) — wire-rate parity with Centaur (`844,783 ± 67,088 tok/s`) with **lower median TTFT (`16.31 ms` vs. `17.26 ms`)** and **`1.65×` (+65.0%)** over prior `@570620a`.
- **Single-principal `C=64` (`P=1`, `EGRESS_INFLIGHT_WHO=256`):** `1,166,721 ± 253,363 tok/s` (`0` HTTP 429s across `114,079` streams).

## Go Microbenchmarks (Before → After)

| Benchmark | Before | After | Speedup |
|---|---:|---:|---:|
| `BenchmarkSSEScrub64Chunks` | `963,546 ns` · `512 allocs` | **`7,007 ns` · `0 B` · `0 allocs`** | **137.5×** |
| `BenchmarkVerifierMLDSA65_HanzoAI` | `758,523 ns` · `139 allocs` | **`3,336 ns` · `0 B` · `0 allocs`** | **227.4×** |
| `BenchmarkAuditWrite_File` | `268,393 ns` · `42 allocs` | **`1,985 ns` · `320 B` · `2 allocs`** | **135.2×** |
| `BenchmarkRouteSSE64_App` (E2E) | `3,864,246 ns` · `1,140 allocs` | **`613,760 ns` · `501 allocs`** | **6.30×** |
| `BenchmarkZapMuxStreamBody_64Chunks` (`ingress`) | `51,048 ns` · `201 allocs` | **`23,501 ns` · `6 allocs`** | **2.17×** |

## Security & Integrity

- **8 / 8 live wire checks PASS:** Pure-PQ mTLS 1.3 (`MLKEM1024 + ML-DSA-65`, ALPN `zap-stream/1`), rejecting classical P-256, hybrid `X25519MLKEM768`, plaintext, and missing client certs fail-closed; strict `MLDSA65`-only JWT default (`ES256` rejected with `401`).
- **Custody & scrubbing:** `CAP_IPC_LOCK` `mlockall()` (`VmLck: 1,901,168 kB`), `readOnlyRootFilesystem: true`, PQ-age KMS sealing, exact `span=4` SSE secret scrubbing (`33,990,400` chunks), `578,036` append-only JSONL audit records, `0` secret leaks, `0` errors across `531,100` measured streams (`100.00%` `auth_ok == stream == total`).
- **Footprint (`1900m / 1280Mi`):** Idle RSS `126.6 MiB`, peak RSS `651.73 MiB`, peak WS `696.55 MiB`, avg/peak CPU `1.251 / 1.788` cores, `0` restarts, `0` OOMKills.
