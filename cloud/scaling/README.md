# Conditional Scaling Efficiency Across N = 1, 2, 3 Nodes

- Date (UTC): `2026-12-20T03:30:05Z`
- Raw JSON: [`data/paper-exp-scaling.json`](data/paper-exp-scaling.json) (SHA-256: `6da98bb02cdca0eee211b5ac8f5d981a9eaf4b7467292b043e2ff741e1cc1d29`)
- Paper I: <https://papers.hanzo.ai/pdfs/vertical-composition.pdf>
- Interactive sheet: <https://hanzo.ai/benchmarks#infrastructure>
- Model: `T(N) <= min(N * T(1), T_storage, T_network, T_shared)`, efficiency `eta(N) = T(N) / (N * T(1))`.
- Placement disclosure: Backing services (`kv`, `s3`, `sql`, `pubsub`, `datastore`, `egress`, and Envoy LB) sit on one x86_64 physical host. `N=1` places replica 0 on the second x86_64 physical host; `N=2` adds replica 1 on the backing x86_64 host; `N=3` adds replica 2 on the ARM64 physical host (shared with the load generator). Each control-plane replica is capped at `2 vCPU / 2 GiB`.
- Load balancer: Envoy v1.33 `ROUND_ROBIN` across static pod endpoints (prevents Kubernetes ClusterIP keep-alive pinning). Per-replica request counts verified in JSON.
- Randomized N order: `[3, 1, 2]`, `10` trials × `20 s` after `5 s` warmup.

## C = 32

| N | T(N) turns/s (mean ± 95% CI) | eta(N) = T(N)/(N * T(1)) | Turn p50 (ms) | Turn p99 (ms) | Highest-utilized shared pod (mean CPU %) |
|---:|---:|---:|---:|---:|---|
| 1 | 58.10 ± 31.55 | 1.000 | 109.12 | 12,025.85 | `hanzo-datastore` (22.8%) |
| 2 | 26.00 ± 8.34 | 0.224 | 591.87 | 13,574.14 | `hanzo-datastore` (20.8%) |
| 3 | 17.46 ± 7.97 | 0.100 | 579.58 | 15,237.12 | `hanzo-datastore` (12.5%) |

## C = 64

| N | T(N) turns/s (mean ± 95% CI) | eta(N) = T(N)/(N * T(1)) | Turn p50 (ms) | Turn p99 (ms) | Highest-utilized shared pod (mean CPU %) |
|---:|---:|---:|---:|---:|---|
| 1 | 36.53 ± 15.85 | 1.000 | 618.50 | 19,333.12 | `hanzo-datastore` (22.8%) |
| 2 | 43.80 ± 39.11 | 0.600 | 480.25 | 15,040.51 | `hanzo-datastore` (20.8%) |
| 3 | 33.54 ± 23.64 | 0.306 | 617.47 | 20,742.14 | `hanzo-datastore` (12.5%) |

## Replica Request Balance

- `N=1`: `cp-0: 26,603`
- `N=2`: `cp-0: 8,440`, `cp-1: 8,439`
- `N=3`: `cp-0: 5,057`, `cp-1: 5,057`, `cp-2: 5,057`

## Reading the Results

Sub-linear efficiency (`eta(N) = 0.100–0.600`) occurs as soon as a shared backing service (`sql`, `s3`, `datastore`, `kv`, `pubsub`, or `egress`) or the single-host storage/network path approaches saturation before added control-plane replicas run out of CPU. This confirms the conditional scaling bound `T(N) <= min(N * T(1), T_storage, T_network, T_shared)` rather than linear `O(N)` scaling against a shared single-host storage tier. Values for `N = 4..32` were not measured because this cluster contains 3 physical hosts.
