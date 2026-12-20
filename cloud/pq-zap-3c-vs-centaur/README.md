# 3-Container Pure-PQ ZAP Hanzo Cloud (`CLOUD_PLUGINS=iam,ai`) vs. Paradigm Centaur Complete (`4 vCPU / 4 GiB`)

- **Date (UTC):** `2026-12-20T07:48:16Z`
- **Dataset:** [`data/hanzo-pq-zap-native-3c-vs-centaur.json`](data/hanzo-pq-zap-native-3c-vs-centaur.json) (`SHA-256: 286ac3c25524fe7fbeb25efb8849901836d618a3f6eb969460a133435a682966`)
- **Ledger Runs:** `vac-20261220-pq-zap-3c-hanzo-t1a-mldsa65-mint`, `vac-20261220-pq-zap-3c-hanzo-t1b-mldsa65-session`, `vac-20261220-pq-zap-3c-hanzo-t2-paced-pq-zap`, `vac-20261220-pq-zap-3c-hanzo-t3-unpaced-pq-zap`
- **Interactive Sheet:** <https://hanzo.ai/benchmarks#infrastructure>

## Summary

3-container Hanzo Cloud Core (`hanzo-ingress@7195889` `200m/512Mi` + `hanzo-cloud@ae9e7fe` `CLOUD_PLUGINS=iam,ai` embedded SQLCipher SQLite IAM `1900m/2304Mi` + `hanzo-egress@570620a` `1900m/1280Mi` exact 1:1 proxy parity) under the identical `4 vCPU / 4 GiB` cap (`5 × 5,000 ms` trials, Student-t 95% CI):

- **Idle footprint & boot:** **`151.20 MiB` idle RSS** (`hanzo-cloud 55.95`, `hanzo-egress 82.38`, `hanzo-ingress 12.88 MiB`) — **`-42.2%` lower RSS than warmed Centaur (`261.51 MiB`)** and **`3.27×` lower than 9-container Hanzo (`494.75 MiB`)**, with **`1.0 s` container boot** (`407.63 MiB` total static binaries vs. `4,041.32 MiB` Centaur compressed OCI images), `0` CRDs, `0` external databases, `0` restarts.
- **Control plane (`MLDSA65` over direct Pure-PQ ZAP `:9653`):**
  - Fresh `MLDSA65` OAuth mint + `/v1/iam/organizations` (`C=64`): `450.9 ops/s` (`+37.3%` over RS256 HTTPS-edge `328.4 ops/s`).
  - Fresh `MLDSA65` OAuth mint + `/v1/models` (`C=64`): `530.7 ops/s` (`+61.0%`).
  - Steady-state `MLDSA65` session → `/v1/iam/organizations` (`C=64`): **`2,152.7 ± 187.0 ops/s`** (`p50 27.28 ms`, `p99 71.74 ms`, `0` errors across `53,997` reads; `81.7%` of Centaur's classical HTTP/Postgres `2,634.3 ops/s` while executing Pure-PQ `MLKEM1024 + ML-DSA-65` ZAP + FIPS-204 `MLDSA65` verify + SQLCipher SQLite).
- **Streaming baseline (`hanzo-egress@570620a`, prior to Turbo `@dd0bc7c`):** `503,475 tok/s` paced / `503,534 tok/s` unpaced at `C=256` (`+62.9%` / `+37.6%` over 2-hop HTTPS-edge; superseded by Turbo [`gateways/egress-turbo/`](../../gateways/egress-turbo/README.md) at `1,503,484 tok/s`).
- **Live wire matrix (`3/3 PASS`):** Both `hanzo-cloud:9653` and `hanzo-egress:9653` enforce strict Pure-PQ `MLKEM1024 + ML-DSA-65` ZAP (rejecting classical, hybrid `X25519MLKEM768`, plaintext, and missing client certs) + strict `MLDSA65`-only JWTs (`ES256` rejected `401`) + `mlockall()` (`VmLck: 1,297,596 kB`).
- **Disclosure:** `hanzo-cloud`'s outer `SanitizeIdentity` middleware (`hanzo.ai/authz/edge`) currently skips `"kty":"MLDSA"` JWKs fail-closed; adding `"kty":"MLDSA"` parsing there is the follow-up PR for `MLDSA65`-authenticated `POST /v1/chat/completions` through `hanzo-cloud`'s embedded AI gateway.
