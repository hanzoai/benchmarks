# Complete Paradigm Centaur (`v2026.12.18`) vs. Complete Hanzo (9 Containers)

- Date (UTC): `2026-12-19T20:13:18Z`
- Raw JSON: [`data/full-centaur-vs-full-hanzo.json`](data/full-centaur-vs-full-hanzo.json)
- Portable Harness: [`harness/`](harness/)
- Interactive sheet: <https://hanzo.ai/benchmarks#infrastructure>
- Topology: ARM64 physical host (client + deterministic mock LLM, `4 vCPU / 2 GiB` cap) to x86_64 physical host over switched physical LAN (SUT, strict `4 vCPU / 4 GiB` total stack cap across all containers, sequential 1 stack at a time, CPU-only, zero GPU touch).
- Methodology: `HdrHistogram-go v1.4.0`, `5` trials × `2,000 ms` after `1,000 ms` warmup, Student-t 95% CI (`df=4`, `t=2.776`), kubelet `/stats/summary` cgroup RSS and working-set sampling.

## Summary of Findings

### Where Paradigm Centaur Complete (`v2026.12.18`) Leads in This Run

1. High-concurrency LLM throughput inside the `4 vCPU / 4 GiB` total stack cap: Centaur `iron-proxy` (`1900m / 1280Mi`, 1 hop, classical ECDSA P-256 MITM TLS, zero JSON billing/metering) achieved `844,783 ± 67,088 tok/s` at `C=256` paced (TTFT p50/p99 `17.26 / 49.95 ms`) and `884,447 ± 77,853 tok/s` at `C=256` unpaced (`1.8525` avg CPU cores, `0` errors across `163,683` verified mock requests). Hanzo Complete ran 2 hops (`zen` at `1050m` + `egress` at `1050m`, Pure-PQ mTLS 1.3 `ML-KEM-1024 + ML-DSA-65` on every hop plus JSON parse/metering in `zen`), reaching `388,991 ± 27,764 tok/s` paced (`C=256`, `zen` avg `0.7079` + `egress` `0.5400` cores) and `387,684 ± 13,309 tok/s` unpaced (`zen` avg `0.9027` + `egress` `0.5888` cores, with `zen` CPU-saturated at its `1050m` cap); 3-hop `ingress -> zen -> egress` reached `419,064 ± 13,683 tok/s` at `C=256` paced.
2. Control-plane `C=1..64` throughput (Test 1): Centaur's 2-step `POST /oauth/token` + `GET /api/session/...` (with live Postgres `refresh_api_client` re-check) reached `2,634.3 [2,431.4, 2,837.2] ops/s` at `C=64` (p50 `18.43 ms`, `0` errors across `54,443` ops). Hanzo's `egress-stub` + `hanzo-cloud /v1/models` (catalog serialization under `600m` CPU cap) reached `116.8 [101.1, 132.5] ops/s` at `C=64`, and `hanzo-cloud /readyz` reached `458.8 [405.7, 511.8] ops/s`.
3. Idle RAM footprint and compressed image size: Centaur Complete idled at `100.91 MiB` RSS / `224.91 MiB` WS post-boot (`261.51 MiB` RSS / `383.30 MiB` WS warmed with `iron-proxy`), vs. Hanzo Complete `494.75 MiB` RSS / `881.57 MiB` WS (driven by unified `hanzo-cloud` at `353.57 MiB` RSS loading 30+ subsystems and OLAP `datastore` at `86.70 MiB` RSS; `zen + egress` alone = `4.17 MiB` RSS). Total compressed image size: Centaur `4,041.32 MiB` (`centaur-agent` = `3,145.66 MiB`) vs. Hanzo `6,096.29 MiB` (`cloud` unified image = `5,379.14 MiB`; other 8 images combined = `717.15 MiB`).

### Where Hanzo Complete (9 Containers) Leads in This Run

1. Single-stream latency (`C=1`): `3.95 ms` TTFT p50 / `5.49 ms` p99 (`10.80 / 13.10 ms` E2E, `91.3 ± 3.3 req/s`) over 2-hop Pure-PQ mTLS 1.3 vs. Centaur `4.07 ms` p50 / `7.15 ms` p99 (`10.85 / 14.43 ms` E2E, `89.4 ± 3.9 req/s`) over 1-hop classical ECDSA P-256.
2. Cold boot to all-ready (cached images): `8.0 s` total across all 9 pods (`zen`/`egress`/`kv` `1.0 s`, `datastore`/`pubsub` `2.0 s`, `ingress` `3.0 s`, `sql` `5.0 s`, `s3` `6.0 s`, `cloud` `8.0 s`), with zero external Slack dependency. Centaur required `12.0 s` (`api-rs`), `8.0 s` (`postgres`), `7.0 s` (`proxy-sync` ×2 and `token-broker`), a `14 s` pre-install CRD hook Job, 73 Postgres migrations, and 4 manual chart/runtime workarounds; `slackbotv2` entered CrashLoopBackOff (`invalid_auth`) without a live Slack token.
3. Zero cluster-scoped blast radius: `0` CRDs, `0` ClusterRoles, `0` ClusterRoleBindings, `0` Roles, `0` RoleBindings, and `1` ServiceAccount vs. Centaur's `4` CRDs, `3` ClusterRoles, `2` ClusterRoleBindings, `1` Role, `1` RoleBinding, `5` ServiceAccounts, and `14` chart NetworkPolicies.
4. Post-quantum wire crypto and fail-closed secret custody: Pure-PQ mTLS 1.3 verified on wire (`TLS 1.3 / MLKEM1024 / TLS_AES_128_GCM_SHA256 / peer=ML-DSA-65 / local=ML-DSA-65 / classical_downgrade_blocked=True`), `0` plaintext upstream provider keys in `cloud` or `zen`, and production `hanzoai/egress:sha-8243872d` failed closed refusing to boot without `CAP_IPC_LOCK` `mlockall()` and live IAM + KMS + `age1pq1...` sealing. Centaur uses classical ECDSA P-256 MITM TLS, no `mlockall`, 12 required plaintext secret env keys, `1password-credentials.json`, Firewall CA private key, and plaintext `BENCH_UPSTREAM_KEY` in `iron-proxy` env.
5. Integrated platform scope: includes ClickHouse-compatible OLAP `datastore`, S3 object storage `s3`, NATS/JetStream `pubsub`, Redis-compatible `kv`, `ingress`, Postgres 19 `sql`, and 30+ Cloud subsystems inside `cloud`.

## Component Inventory

| Metric | Paradigm Centaur Complete (`v2026.12.18`) | Hanzo Complete (9 Containers) |
|---|---:|---:|
| Steady-state containers | 12 (11 running + `slackbotv2` CrashLoop) | 9 (all `1/1` Running) |
| Namespaces | 2 | 1 |
| CRDs installed | 4 (`agents.x-k8s.io`) | 0 |
| ClusterRoles / ClusterRoleBindings | 3 / 2 | 0 / 0 |
| Roles / RoleBindings | 1 / 1 | 0 / 0 |
| ServiceAccounts | 5 | 1 |
| NetworkPolicies (chart) | 14 (+1 bench allow) | 0 (bench namespace) |
| Postgres migrations applied | 73 (`61` session + `12` console) | n/a (clean emptyDir) |
| Total compressed image size (`linux/amd64`) | 4,041.32 MiB | 6,096.29 MiB |
| Plaintext secret env keys required to boot | 12 + 3 secret volumes | 0 provider keys in `cloud`/`zen` |
| RuntimeClass | `runc` (no Kata/gVisor on node) | `runc` (`CAP_IPC_LOCK` on `egress`) |
| Cold boot (cached images, excl. pulls) | `12.0 s` (`api-rs`) / `8.0 s` (`postgres`) / `7.0 s` (`proxy-sync`, `token-broker`) | `8.0 s` total (`1.0–8.0 s` per pod) |

## Test 1 — Control Plane (`C=1, 16, 64`, 5 Trials × 2 s, 1 s Warmup)

| Stack / Path | C | Ops/s [95% CI] | p50 | p95 | p99 | p99.9 | OK | Err |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Centaur (`POST /oauth/token` + `GET /api/session/...` w/ DB re-check) | 1 | 509.2 [419.4, 598.9] | 1.76 ms | 3.11 ms | 5.55 ms | 15.66 ms | 5,093 | 0 |
| Centaur (`POST /oauth/token` + `GET /api/session/...` w/ DB re-check) | 16 | 2,290.3 [1,512.4, 3,068.2] | 4.22 ms | 15.39 ms | 85.54 ms | 108.74 ms | 22,918 | 0 |
| Centaur (`POST /oauth/token` + `GET /api/session/...` w/ DB re-check) | 64 | 2,634.3 [2,431.4, 2,837.2] | 18.43 ms | 43.17 ms | 117.89 ms | 158.66 ms | 26,432 | 0 |
| Hanzo (`egress-stub /oauth/token` + `cloud /v1/models`) | 1 | 79.2 [73.8, 84.6] | 7.00 ms | 35.85 ms | 62.23 ms | 98.81 ms | 792 | 0 |
| Hanzo (`egress-stub /oauth/token` + `cloud /v1/models`) | 16 | 136.4 [132.3, 140.5] | 100.61 ms | 219.03 ms | 228.07 ms | 229.86 ms | 1,365 | 0 |
| Hanzo (`egress-stub /oauth/token` + `cloud /v1/models`) | 64 | 116.8 [101.1, 132.5] | 442.57 ms | 740.56 ms | 743.12 ms | 1,073.05 ms | 1,173 | 0 |
| Hanzo (`cloud /readyz`) | 1 | 401.4 [368.1, 434.7] | 1.24 ms | 2.94 ms | 41.78 ms | 68.21 ms | 4,015 | 0 |
| Hanzo (`cloud /readyz`) | 16 | 450.5 [433.0, 468.0] | 8.89 ms | 106.05 ms | 182.73 ms | 221.77 ms | 4,510 | 0 |
| Hanzo (`cloud /readyz`) | 64 | 458.8 [405.7, 511.8] | 97.12 ms | 376.57 ms | 555.47 ms | 823.71 ms | 4,607 | 0 |

## Test 2 — Paced LLM Streaming (`2.0 ms` TTFT + `64 × 100 µs`, 256 tok/stream)

| Stack / Path | C | Req/s ± CI95 | Tok/s ± CI95 | TTFT p50 | TTFT p95 | TTFT p99 | TTFT p99.9 | E2E p50 | E2E p99 | OK | Err (%) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Centaur Complete (`iron-proxy` 1900m, 1-hop MITM TLS) | 1 | 89.4 ± 3.9 | 22,883 ± 1,001 | 4.07 ms | 4.89 ms | 7.15 ms | 30.50 ms | 10.85 ms | 14.43 ms | 897 | 0 (0.00%) |
| Centaur Complete (`iron-proxy` 1900m, 1-hop MITM TLS) | 24 | 1,832.4 ± 86.0 | 469,095 ± 22,019 | 5.02 ms | 6.42 ms | 7.71 ms | 22.89 ms | 12.41 ms | 17.09 ms | 18,392 | 0 (0.00%) |
| Centaur Complete (`iron-proxy` 1900m, 1-hop MITM TLS) | 64 | 2,849.6 ± 181.5 | 729,496 ± 46,470 | 5.78 ms | 9.04 ms | 14.61 ms | 109.82 ms | 21.15 ms | 95.81 ms | 28,857 | 0 (0.00%) |
| Centaur Complete (`iron-proxy` 1900m, 1-hop MITM TLS) | 256 | 3,299.9 ± 262.1 | 844,783 ± 67,088 | 17.26 ms | 36.64 ms | 49.95 ms | 273.15 ms | 81.86 ms | 217.73 ms | 33,698 | 0 (0.00%) |
| Hanzo Complete (`zen` 1050m -> `egress` 1050m, Pure-PQ ZAP) | 1 | 91.3 ± 3.3 | 23,374 ± 853 | 3.95 ms | 4.61 ms | 5.49 ms | 7.39 ms | 10.80 ms | 13.10 ms | 916 | 0 (0.00%) |
| Hanzo Complete (`zen` 1050m -> `egress` 1050m, Pure-PQ ZAP) | 24 | 1,180.0 ± 42.6 | 302,081 ± 10,914 | 5.59 ms | 19.31 ms | 32.14 ms | 39.10 ms | 17.07 ms | 41.89 ms | 11,878 | 0 (0.00%) |
| Hanzo Complete (`zen` 1050m -> `egress` 1050m, Pure-PQ ZAP) | 64 | 1,312.6 ± 69.3 | 336,035 ± 17,743 | 15.70 ms | 61.53 ms | 75.90 ms | 167.04 ms | 44.70 ms | 93.44 ms | 13,374 | 0 (0.00%) |
| Hanzo Complete (`zen` 1050m -> `egress` 1050m, Pure-PQ ZAP) | 256 | 1,519.5 ± 108.5 | 388,991 ± 27,764 | 127.30 ms | 192.25 ms | 277.76 ms | 440.32 ms | 162.18 ms | 310.01 ms | 16,391 | 0 (0.00%) |
| Hanzo Complete (`ingress` 350m -> `zen` -> `egress` SSE) | 1 | 88.4 ± 3.8 | 22,643 ± 983 | 3.98 ms | 4.82 ms | 5.90 ms | 31.45 ms | 11.00 ms | 14.06 ms | 887 | 0 (0.00%) |
| Hanzo Complete (`ingress` 350m -> `zen` -> `egress` SSE) | 24 | 728.0 ± 34.3 | 186,364 ± 8,783 | 5.62 ms | 58.59 ms | 72.96 ms | 77.89 ms | 14.64 ms | 83.33 ms | 7,386 | 0 (0.00%) |
| Hanzo Complete (`ingress` 350m -> `zen` -> `egress` SSE) | 64 | 975.3 ± 46.1 | 249,675 ± 11,793 | 11.22 ms | 87.74 ms | 92.22 ms | 183.04 ms | 81.34 ms | 157.57 ms | 10,117 | 0 (0.00%) |
| Hanzo Complete (`ingress` 350m -> `zen` -> `egress` SSE) | 256 | 1,637.0 ± 53.4 | 419,064 ± 13,683 | 102.53 ms | 200.45 ms | 209.92 ms | 302.08 ms | 126.02 ms | 292.61 ms | 17,843 | 0 (0.00%) |

## Test 3 — Unpaced Saturation (`0 ms` Mock Sleep, 256 tok/stream)

| Stack / Path | C | Req/s ± CI95 | Tok/s ± CI95 | TTFT p50 | TTFT p95 | TTFT p99 | TTFT p99.9 | E2E p50 | E2E p99 | OK | Err (%) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Centaur Complete (`iron-proxy` 1900m, 1-hop MITM TLS) | 64 | 3,130.3 ± 88.6 | 801,353 ± 22,682 | 4.25 ms | 8.05 ms | 10.44 ms | 18.75 ms | 20.16 ms | 27.17 ms | 31,491 | 0 (0.00%) |
| Centaur Complete (`iron-proxy` 1900m, 1-hop MITM TLS) | 256 | 3,454.9 ± 304.1 | 884,447 ± 77,853 | 15.78 ms | 35.58 ms | 51.39 ms | 172.54 ms | 76.80 ms | 171.65 ms | 35,926 | 0 (0.00%) |
| Hanzo Complete (`zen` 1050m -> `egress` 1050m, Pure-PQ ZAP) | 64 | 1,467.6 ± 64.3 | 375,712 ± 16,464 | 32.86 ms | 70.66 ms | 78.40 ms | 175.10 ms | 42.17 ms | 85.06 ms | 15,067 | 0 (0.00%) |
| Hanzo Complete (`zen` 1050m -> `egress` 1050m, Pure-PQ ZAP) | 256 | 1,514.4 ± 52.0 | 387,684 ± 13,309 | 130.94 ms | 203.65 ms | 277.25 ms | 377.60 ms | 163.58 ms | 371.97 ms | 16,442 | 0 (0.00%) |

## Resource Footprint & Efficiency (All Inside `4 vCPU / 4 GiB` Total Stack Cap)

| Stack / Phase | RSS (MiB) | Working Set (MiB) | Avg CPU (cores) | C=256 Tok/s per GiB Peak RSS | OOMKilled |
|---|---:|---:|---:|---:|---:|
| Centaur Complete — Idle (post-boot, no `iron-proxy`) | 100.91 | 224.91 | — | — | 0 |
| Centaur Complete — Idle (warmed, w/ `iron-proxy`) | 261.51 | 383.30 | — | — | 0 |
| Centaur Complete — Test 1 Peak | 219.56 | 352.84 | 0.8091 | — | 0 |
| Centaur Complete — Test 2 Peak | 318.26 | 447.06 | 0.8301 | 2,718,086 | 0 |
| Centaur Complete — Test 3 Peak | 329.93 | 458.14 | 1.8830 | 2,745,049 | 0 |
| Hanzo Complete — Idle (9 containers) | 494.75 | 881.57 | — | — | 0 |
| Hanzo Complete — Test 1 Peak | 551.28 | 659.42 | 0.5857 | — | 0 |
| Hanzo Complete — Test 2a Peak (Pure-PQ ZAP) | 737.61 | 856.64 | 1.3202 | 540,023 | 0 |
| Hanzo Complete — Test 2b Peak (Ingress SSE) | 740.29 | 863.12 | 1.3271 | 579,667 | 0 |
| Hanzo Complete — Test 3 Peak (Pure-PQ ZAP) | 834.68 | 959.37 | 1.6876 | 475,617 | 0 |

## Disclosures

- Centaur chart/runtime patches applied for the bench: added `emptyDir` volume for `postgres.persistence.enabled=false`, applied `appArmorProfile: Unconfined` + `runAsUser: 999` + `PGDATA` + `startupProbe` for `paradedb/paradedb:0.23.0-pg16`, used `ironProxy.secretSource=env` with dummy 1Password credentials, and exposed `mock-llm` on Kubernetes Service port 443 because `codex.customProviders` rejects explicit ports.
- Hanzo disclosures: production `hanzoai/egress:sha-8243872d` passed `mlockall()` under `CAP_IPC_LOCK` and failed closed without live IAM + KMS + `age1pq1...`; for mock-LLM streaming, the `zap-proto.io/go v1.9.10` Pure-PQ mTLS 1.3 egress relay binary with RFC 8707 OAuth2 stub occupied the `hanzo-egress` pod slot. Empty `/var/lib/cloud` lacked a seeded `iam.db`, so Test 1a hit the OAuth2 mint stub + `cloud /v1/models` and Test 1b hit `cloud /readyz`.
