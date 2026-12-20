# Reproducible Full-Stack Benchmark: Paradigm Centaur Complete vs. Hanzo Complete

Portable, single-command cross-node Kubernetes benchmark harness (CPU-only, zero GPU) matching:
- Stack 1 — Paradigm Centaur Complete (`v2026.12.18`, chart `0.1.247`, git `252da02335ce`): all chart components including `onepassword-connect` (`connect-api` + `connect-sync`), `agent-sandbox-controller` `v1.0.9` + 4 `agents.x-k8s.io` CRDs (via pre-install hook Job), `centaur-api-rs` (73 Postgres migrations + Console + `/oauth/token`), `paradedb/paradedb:0.23.0-pg16`, `centaur-proxy-sync` (×2), `centaur-token-broker`, `centaur-repo-cache` DaemonSet, `centaur-workflow-discovery`, `centaur-slackbotv2`, and managed-mode `centaur-iron-proxy` synced from `proxy-sync` + Postgres.
- Stack 2 — Hanzo Complete (9 containers): `ingress:v1.10.31`, `cloud:sha-18399da76-unified`, `zen:sha-3932d6de9`, `egress:sha-8243872d` (with explicit Pure-PQ `zap-proto.io/go v1.9.10` relay disclosure for mock upstream; production `hanzoai/egress` enforces `CAP_IPC_LOCK` `mlockall()` and IAM+KMS+`age1pq1` sealing fail-closed), `kv:9.2.2`, `sql:19.0.2`, `s3:v1.0.50`, `pubsub:1.5.3`, `datastore:26.11`.

## Pinned Image Digests (`linux/amd64`)
| Stack | Component | Ref | Compressed MiB |
|---|---|---|---:|
| Centaur | `api-rs` | `ghcr.io/paradigmxyz/centaur/centaur-api-rs:v2026.12.18@sha256:3a327bc3daeec624dae881fcc28b2cfd62762f5839082a4e18963a894e86ac87` | 86.41 |
| Centaur | `proxy-sync` | `ghcr.io/paradigmxyz/centaur/centaur-proxy-sync:v2026.12.18@sha256:21b73cd6d9000967fc837df52f649ccec58053a55427af18672eb73c0f718f0a` | 34.90 |
| Centaur | `token-broker` | `ghcr.io/paradigmxyz/centaur/centaur-token-broker:v2026.12.18@sha256:362d26e0cbf1308b669fcd90083dd12ecf6e76cb92e972a8f69fb4ac131b6f58` | 35.35 |
| Centaur | `iron-proxy` | `ghcr.io/paradigmxyz/centaur/centaur-iron-proxy:v2026.12.18@sha256:4862485a974b7fc21eac86489faf34c88dd7856777380d5b4926c27c2baec5c6` | 23.29 |
| Centaur | `slackbotv2` | `ghcr.io/paradigmxyz/centaur/centaur-slackbotv2:v2026.12.18@sha256:f6a2c415a2d69ebf31328c2bedd600fbe4027c3bfb784710a32d4aeeaaec69e0` | 103.13 |
| Centaur | `agent` | `ghcr.io/paradigmxyz/centaur/centaur-agent:v2026.12.18@sha256:3970a8727d8c979ba53ad228f314b0b8893608eb165d6d4a635848cd9a818b62` | 3145.66 |
| Centaur | `codemode` | `ghcr.io/paradigmxyz/centaur/centaur-codemode:v2026.12.18@sha256:b63d6f28c2d4ef8b997676024d4517b52d61653c18d48c7c08b2852a1df4f2d5` | 48.90 |
| Centaur | `postgres` | `paradedb/paradedb:0.23.0-pg16@sha256:c48ba376cdd95b9c3360536d64caeef7e3062959df86d3e4385b0e8e9d0b4798` | 499.53 |
| Centaur | `agent-sandbox-controller` | `registry.k8s.io/agent-sandbox/agent-sandbox-controller:v1.0.9@sha256:9452c5ea64dd3535572885ea9e87e4cd54a2cc03c7686450adc7896586e22893` | 15.76 |
| Centaur | `connect-api` | `1password/connect-api:1.8.2@sha256:9de67675e3802b554635c446308e9747d159cdc91e0ae205e2ed6ca021df4caa` | 25.85 |
| Centaur | `connect-sync` | `1password/connect-sync:1.8.2@sha256:215b51e8fc3ad20db57c9471648b33b9815cf884dffd23b6520c1197eb8e27b7` | 22.54 |
| Hanzo | `ingress` | `oci.hanzo.ai/hanzoai/ingress:v1.10.31@sha256:a07488cd3d9bbaf9c11384d7ef5c70316eeac2a3a4b19c16389bb4a4bec9fd37` | 42.34 |
| Hanzo | `cloud` | `oci.hanzo.ai/hanzo-inc/cloud:sha-18399da76-unified@sha256:b3873482afa994feab2d9eae59fda0162f953d05eae935e9d55332f733d6c722` | 5379.14 |
| Hanzo | `zen` | `oci.hanzo.ai/hanzo-inc/zen:sha-3932d6de9@sha256:f3c5cb5e12c289579893e383da37010a06e037694dde544f8ce8a2f3da1278a4` | 16.01 |
| Hanzo | `egress` | `oci.hanzo.ai/hanzoai/egress:sha-8243872d@sha256:a997686707e695395f5821c6ed7884ae56a6dee270339d4c1a4c490682c7b9a3` | 16.24 |
| Hanzo | `kv` | `oci.hanzo.ai/hanzoai/kv:9.2.2@sha256:e4d61aec90e55f7cd21fc09990ea09f0586aeed892146e928fc6aff1406a446e` | 24.48 |
| Hanzo | `sql` | `oci.hanzo.ai/hanzoai/sql:19.0.2@sha256:c9dccea62a655db8e7e64ac90789c5191473aa60ea677c5c73a4df0bca19e7b9` | 300.00 |
| Hanzo | `s3` | `oci.hanzo.ai/hanzoai/s3:v1.0.50@sha256:5ed7a6323496022732341f11dc3f128591f201c1eccf632cbf16fb51e876b2cf` | 28.89 |
| Hanzo | `pubsub` | `oci.hanzo.ai/hanzoai/pubsub:1.5.3@sha256:7cc1f28e8691f881a5d67bc6ab9598ae9a657ab9ef43521a1a2ae1cb57b4173b` | 15.40 |
| Hanzo | `datastore` | `oci.hanzo.ai/hanzoai/datastore:26.11@sha256:9ac6e106f1e581188bbc291ea005c1a8f7fb94a9d31b44fd3d0a25a378eebc00` | 273.79 |

## Requirements
- Two Kubernetes nodes (`CLIENT_NODE`, `SERVER_NODE`) connected over a switched LAN.
- `kubectl`, `helm`, `go >= 1.27` (stdlib `crypto/mldsa` Pure-PQ ML-DSA-65 certificates), `openssl`, `python3`.

## Quick Start
```bash
export CLIENT_NODE=<arm64-client-node>
export SERVER_NODE=<x86_64-sut-node>
./scripts/run-all.sh
```

## Offline Benchmark Note (`slackbotv2`)
Without a live Slack workspace token, Centaur's `slackbotv2` exits on `Slack auth.test failed: invalid_auth`. For offline/air-gapped benchmark runs, patch only the `slackbotv2` container command to sit idle (`sleep infinity`) — keeping the container, image (`103.13 MiB`), pod slot, and resource overhead accounted for in the full-stack footprint while eliminating CrashLoopBackOff noise.
