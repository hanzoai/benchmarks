# 100-Agent Live Scale Benchmark: Paradigm Centaur (`v2026.12.18`) vs. Hanzo 3-Container Core

- **Date (UTC):** `2026-12-20T08:39:04Z`
- **Dataset:** [`data/bench-100-agents-centaur-vs-hanzo.json`](data/bench-100-agents-centaur-vs-hanzo.json) (`SHA-256: 7f3323ca6b7e34ba51cb623207ea5cf20414364cc1377f57a8f0ab3be408498e`)
- **Ledger Runs:** `vac-20261220-100agents-centaur-v2026-12-18`, `vac-20261220-100agents-hanzo-3c-pq-zap`
- **Interactive Sheet:** <https://hanzo.ai/benchmarks#infrastructure>
- **Paper I (Vertical Composition):** <https://papers.hanzo.ai/pdfs/vertical-composition.pdf>

## Summary (`N = 0 → 1 → 10 → 25 → 50 → 100` Concurrent Isolated Agents)

Both stacks ran sequentially on the same physical x86_64 SUT host (`29` allocatable vCPU, `100.55 GiB` RAM, `250` max pods, CPU-only) against the identical live streaming `zen7-flash` completion backend (`max_tokens: 32`, `stream: true`), with kubelet `/stats/summary` cgroup sampling at 1 Hz. Centaur ran under a `32 GiB` envelope; Hanzo 3-Container Core ran under a tighter `16 vCPU / 16 GiB` cap (`ingress 4000m/2Gi`, `cloud-core 8000m/12Gi`, `egress 4000m/2Gi`).

| Metric | Paradigm Centaur (`v2026.12.18`) | Hanzo 3-Container Core (Pure-PQ ZAP) | Comparison |
|---|---:|---:|---:|
| SUT Pods (`N = 0 → 100`) | `8 → 208` (`O(N)`, `+2`/agent) | **`3 → 3` (`O(1)` constant)** | **`69.33×` fewer pods** |
| Total K8s Objects at `N = 100` | `849` (`100` CRs, `315` NetPols, `106` Svcs) | **`10` (`0` CRDs / ClusterRoles / NetPols)** | **`84.9×` fewer objects** |
| Idle RAM (`N = 0`, RSS / WS) | `227.46 / 315.36 MiB` | **`193.49 / 230.15 MiB`** | `1.18×` RSS / `1.37×` WS |
| Peak RAM at `N = 100` (RSS / WS) | `4,242.02 / 7,053.29 MiB` | **`281.20 / 319.49 MiB`** | **`15.09×` RSS / `22.08×` WS** |
| Marginal RAM / Agent (`Δ/100`) | `+40.15` RSS / `+67.38 MiB` WS | **`+0.88` RSS / `+0.89 MiB` WS** | **`45.62×` RSS / `75.71×` WS** |
| Bootstrap / Spawn (`N = 1`) | `19.55 s` | **`1.17 ms`** (`MLDSA65` principal) | **`16,709×` faster** |
| Bootstrap / Spawn (`N = 100`) | `135.45 s` wave (`277.33 s` cum `0→100`) | **`30.15 ms`** (all `100` principals) | **`4,492×` wave (`9,198×` cum)** |
| Teardown Time at `N = 100` | `> 245 s` (timed out + CRD cleanup) | **`~5 s`** | **`~49×` faster** |
| OOMKills Across All `N` | `0` | **`0`** | Equal |

## Full Scale Curves

- **Paradigm Centaur (`v2026.12.18`):** `N=0` (`8` pods, `227.46 / 315.36 MiB`) → `N=1` (`10` pods, `272.34 / 492.42 MiB`, `19.55 s`) → `N=10` (`28` pods, `676.24 / 1,162.62 MiB`, `18.55 s`) → `N=25` (`58` pods, `1,284.76 / 2,197.05 MiB`, `55.08 s`) → `N=50` (`108` pods, `2,259.56 / 3,832.48 MiB`, `48.70 s`) → `N=100` (`208` pods = `83.2%` of 250-pod node limit, `4,242.02 / 7,053.29 MiB`, `135.45 s` wave).
- **Hanzo 3-Container Core:** `N=0` (`3` pods, `193.49 / 230.15 MiB`) → `N=1` (`193.61 / 230.52 MiB`, `1.17 ms`) → `N=10` (`201.20 / 237.95 MiB`, `3.85 ms`) → `N=25` (`205.46 / 242.37 MiB`, `33.24 ms`) → `N=50` (`233.24 / 271.39 MiB`, `11.47 ms`) → `N=100` (`281.20 / 319.49 MiB`, `30.15 ms`).

## Upstream Shedding Disclosure

Both stacks achieved `100%` complete multi-chunk SSE streams across `N = 1, 10, 25, 50` with `0` OOMKills and `0` local stack errors. At the simultaneous `N = 100` live burst, the shared remote inference backend shed load near ~45–55 concurrent streams: Centaur completed `54/100` full streams (`46` upstream capacity errors; TTFT p50/p99 `2,102.7 / 6,755.0 ms`) and Hanzo completed `44/100` full streams (`56` upstream capacity errors; TTFT p50/p99 `2,539.4 / 11,990.4 ms`), while Hanzo recorded `187/187` structured JSONL audit entries with zero container crashes or OOMKills on either stack.
