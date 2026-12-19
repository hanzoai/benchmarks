# Hanzo Full Stack vs. Paradigm Centaur Full Stack (`v2026.12.18`)

Sanitized head-to-head dataset comparing **Hanzo Full Stack (`hanzo-zen` + `hanzo-egress` Pure-PQ mTLS 1.3 ZAP)** against the live 4-service in-cluster **Paradigm Centaur Full Stack (`pgvector:pg16` + `centaur-proxy-sync` + `centaur-token-broker` + `centaur-iron-proxy`)** under an identical `4 vCPU / 4 GiB` pod cap.

- **Interactive Benchmark Sheet:** <https://hanzo.ai/benchmarks#infrastructure>
- **Committed Dataset:** [`data/fullstack-vs-centaur.json`](data/fullstack-vs-centaur.json) (includes `v1.9.9` baseline, `v1.9.10` paced Workload 1, and `v1.9.10` unpaced Workload 2)
- **Harness:** Shared with [`../../gateways/harness`](../../gateways/harness)

## Hardware & Topology

- **Client + Deterministic Mock LLM:** ARM64 physical host (`linux/arm64`, `2 vCPU / 1 GiB` cap, CPU-only).
- **SUT Host:** x86_64 physical host (`linux/amd64`, strict `4 vCPU / 4 GiB` total pod cap across all containers, sequential 1 stack at a time, zero GPU touch).
- **Statistical Protocol:** `1,000 ms` warmup discard + `5 × 2,000 ms` trials at `C = 1, 24, 64, 256`; Student-t 95% CI (`n=5, df=4, t=2.7764`); `HdrHistogram-go v1.4.0`.

## Pinned Image Digests

| Stack / Service | Pinned Image Digest |
|---|---|
| Hanzo Zen `sha-3932d6de9` (`v1.9.10`) | `oci.hanzo.ai/hanzo-inc/zen:sha-3932d6de9@sha256:f3c5cb5e12c289579893e383da37010a06e037694dde544f8ce8a2f3da1278a4` |
| Hanzo Egress `sha-8243872d` (`v1.9.10`) | `oci.hanzo.ai/hanzoai/egress:sha-8243872d@sha256:a997686707e695395f5821c6ed7884ae56a6dee270339d4c1a4c490682c7b9a3` |
| Hanzo Zen `sha-7e34f3f2d` (`v1.9.9` baseline) | `oci.hanzo.ai/hanzo-inc/zen:sha-7e34f3f2d@sha256:606a2d9b6661adb0242c40a947b8b8fc4f50f048b3d35cf1ac0cbdc53e75e2c2` |
| Hanzo Egress `sha-9cda7702` (`v1.9.9` baseline) | `oci.hanzo.ai/hanzoai/egress:sha-9cda7702@sha256:cb30265f1ba54a07ca891e28d81f4155f26cb82ccf74ee725d18699de76841d8` |
| Paradigm Centaur `pgvector:pg16` | `pgvector/pgvector:pg16@sha256:e838cd233b5941791bc946b55c6bfc7daa2eaab344941e33345e734908a940d5` |
| Paradigm Centaur `proxy-sync` / `token-broker` / `iron-proxy` | `ghcr.io/paradigmxyz/centaur/{centaur-proxy-sync,centaur-token-broker,centaur-iron-proxy}:v2026.12.18` (git `252da02335ce`; `iron-proxy@sha256:4862485a974b7fc21eac86489faf34c88dd7856777380d5b4926c27c2baec5c6`) |

## One-Command Prepare

```bash
CLIENT_NODE=<arm64-client-node> SERVER_NODE=<amd64-server-node> bash gateways/harness/scripts/run-all.sh
```

See [`gateways/README.md`](../../gateways/README.md) for the driver invocation and teardown command.

## Scope Boundary (Complete Centaur Deployment)

During live deployment in an isolated namespace, `centaur-api-rs` completed all 56 PostgreSQL/pgvector migrations (`DATABASE_TEXT_SEARCH=postgres`) and failed closed at startup because `centaur-sandbox-agent-k8s` hard-requires the cluster-scoped `sandboxes.agents.x-k8s.io` CRD and controller. To avoid cluster-wide production impact, this dataset measures the maximal namespace-scoped 4-container Centaur stack (`pgvector:pg16` + `centaur-proxy-sync` + `centaur-token-broker` + `centaur-iron-proxy`). A separate **Complete Centaur deployment** dataset with the full API/sandbox plane will be linked here once run.

## Submitting Results

Open a PR against `hanzoai/benchmarks` with sanitized JSON (no internal hostnames, private RFC1918 IPs, or secrets), pinned image digests, hardware specs, trial count, and CI method.
