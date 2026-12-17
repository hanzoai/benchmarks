# Sovereign Quasar Cloud — Fleet Benchmarks (`2026-12-17 UTC`)

Reproducible live cluster and hardware measurements for the upgraded **`v0.6.6` 5-node tri-brand Quasar PQ mesh** (`dgx`, `evo`, `van`, `isis`, `ra`), native Explorer/AMM/DEX/Bridge APIs, local inference (`hanzo-engine`, `kai-2`, `zen7`), `hanzo-vm 2.1.0`, `hanzoai/s3`, and `LP-0400` Keeper shadow qualification.

- **Measured:** `2026-12-17T09:45:41Z` – `2026-12-17T10:01:37Z`
- **Observer:** `dgx` (Linux ARM64 `aarch64`, Grace-Blackwell class; low-impact non-disruptive live probes)
- **Sanitization:** Generic node role labels only (`dgx`, `evo`, `van`, `isis`, `ra`); zero private IP literals, zero credentials.

> **Strict Honesty on Held Cutovers:**
> - **S3 Quasar master live writer cutover (`010` replication):** **HELD** pending full backup verification and replica reconciliation.
> - **Datastore `<keeper_server>` live cutover (`LP-0400`):** **HELD** (`hanzoai/node#121` shadow-qualified `8/8` live `ReplicatedMergeTree` pass over Quasar BFT, zero NuRaft).
> - **`SANDBOX_KATA_FC` in production Cloud:** **HELD OFF** (`hanzoai/cloud#300`, `hanzoai/hips#155`).
> - **Full-node SQL/KV HA failover qualification:** **IN PROGRESS** (live failover tests were active during `09:57–10:00Z`, noted transparently below).

---

## 1. 5-Node Tri-Brand Quasar PQ Mesh & Embedded EVM (`hanzoai/node v0.6.6`)

- **Topology:** 5 heterogeneous seats (`evo`, `dgx`, `van`, `isis`, `ra`), 1 unified binary (`hanzod`/`luxd`/`zood`, `v0.6.6`, `HANZO_CHAIN_MULTI=1`), **9 co-validated chains**, **`36/36` connected peers**, **`quorum = 4/5` (`ML-DSA-65`)**, `0` duplicate signers.
- **RPC Verification (`:19630`, `n=20` after 2 warmups per chain/node):** **`600/600` zero-error RPCs**, **100% height parity** across all 5 seats (`lux/mainnet` `1,082,822`, `zoo/mainnet` `841`, `hanzo/testnet` `121`).

| Validator Seat | Class / Link | `c` (`96369`) `eth_blockNumber` p50 / p95 (ms) | `zoo` (`200200`) `eth_blockNumber` p50 / p95 (ms) | `hanzo-testnet` (`36962`) `eth_blockNumber` p50 / p95 (ms) | `eth_chainId` p50 range (ms) |
|---|---|---:|---:|---:|---:|
| `dgx` (seat 1) | ARM64 Grace-Blackwell (loopback) | **7.23** / 47.77 | **11.00** / 46.32 | **6.63** / 45.81 | 5.77–14.25 |
| `evo` (seat 0) | x86_64 Ryzen AI Max+ (LAN) | **7.62** / 24.57 | **12.03** / 101.19 | **9.54** / 37.60 | 5.23–12.69 |
| `van` (seat 2) | x86_64 cluster peer (LAN) | **16.61** / 55.15 | **6.64** / 46.87 | **5.47** / 45.83 | 5.44–15.99 |
| `isis` (seat 3) | Apple Silicon (remote mesh) | **43.86** / 81.54 | **28.07** / 84.12 | **50.08** / 92.51 | 28.04–43.52 |
| `ra` (seat 4) | Apple Silicon (remote mesh) | **46.99** / 72.20 | **37.94** / 77.85 | **37.69** / 78.95 | 44.08–64.31 |

- **Live Block Cadence & `4/5` `ML-DSA-65` Quorum Convergence:**
  - Steady heartbeat cadence across `c`, `zoo`, `hanzo-testnet`: **60.0 s p50** (58–62 s, 1 tx/block).
  - Live `4/5` `ML-DSA-65` retry-to-finality convergence (`journalctl` microsecond logs on `dgx`, 100% of blocks finalized with `4–5` votes):
    - `lux/mainnet`: **265.74 ms p50** / 918.69 ms p95 (`n=42` blocks)
    - `zoo/mainnet`: **402.62 ms p50** / 912.58 ms p95 (`n=42` blocks)
    - `zoo/testnet`: **147.53 ms p50** / 598.61 ms p95 (`n=42` blocks)
    - `hanzo/testnet`: **387.42 ms p50** (`n=121` blocks)
    - `lux/testnet`: **359.62 ms p50** (`n=121` blocks)

---

## 2. Native Explorer (`v1.5.59`), In-Process AMM Subgraphs, DEX `trade`, and `lux-bridge`

Cluster-local (`n=20` after 2 warmups, **`20/20` HTTP 200 on every route**, `0` errors) vs. public HTTPS edge (`200 OK` TTFB):

| Service & Route | Cluster-Local p50 / p95 (ms) | Public HTTPS Edge p50 / p95 (ms) | Notes |
|---|---:|---:|---|
| Explorer `/health` (`v1.5.59`, 9 chains) | **3.89** / 12.26 | 192.18 / 379.41 | `api-explore.lux.network/health` |
| Explorer Lux C-Chain `/v1/stats` | **4.54** / 40.23 | 188.89 / 315.24 | `head_block=1,082,782+` |
| Explorer Lux C-Chain `/v1/blocks?limit=5` | **7.35** / 46.84 | 194.22 / 339.00 | `api-explore.lux.network` |
| Explorer Zoo `/v1/explorer/zoo/stats` | **37.40** / 54.35 | 215.68 / 455.08 | Unified multi-chain Explorer API |
| Explorer Hanzo Testnet `/v1/explorer/hanzo-testnet/stats` | **10.93** / 35.60 | 166.49 / 794.84 | `api-explore.hanzo.ai` |
| Native AMM Subgraph `cchain/amm` (`factories`, 32 pools) | **3.19** / 27.75 | 109.72 / 144.45 | In-process GraphQL (zero Graph Node) |
| Native AMM Subgraph `cchain/amm` (`pools(first: 5)`) | **10.32** / 18.89 | 261.08 / 376.19 | In-process GraphQL |
| Native AMM Subgraph `zoo/amm` (`pools(first: 5)`) | **6.65** / 33.39 | 124.88 / 142.85 | In-process GraphQL |
| Native DEX `trade` (`/providers`, `dex:v1.14.56`) | **3.54** / 32.02 | — | Cluster-internal gateway service |
| `lux-bridge` API `/health` | **5.32** / 33.49 | 125.48–201.51 | Reports `BRIDGE_CLASSICAL_COMPAT_UNSAFE` pending PQ bridge cutover |
| `lux-bridge` API `/api/tokens` | **4.58** / 29.86 | 140.79–292.41 | Returns `LUX`, `ZOO`, `AI`, etc. |

---

## 3. Inference (`hanzo-engine`, `kai-2`, `zen7`) & Platform Synthetic Qualify

- **Public Model Catalog (`https://api.hanzo.ai/v1/models`):** **568 models**, **125.48 ms p50** / 241.25 ms p95 TTFB (`10/10` 200 OK; `71.52 ms` in `09:45:41Z` synthetic qualify).
- **`dgx` Local Inference Engines:**
  - `kai-2` guard/router (`:8082/v1/chat/completions`, CUDA, `n=10`): **2.57 ms p50** / **3.97 ms p95** / 4.00 ms p99 (`10/10` 200 OK).
  - `zen7` streaming (`:3690/v1/chat/completions`, CUDA, `max_tokens=32`, shared live cluster host): **TTFT 377.56 ms p50** (301.1–449.8 ms), **decode 7.24 tok/s p50** (4.96–9.38 tok/s).
  - Loaded in unified `hanzod :3690`: `zen7`, `zen7-coder`, `zen7-cyber`, `kai-2` (16 indexed); local service health: `zen :8081` (48 models, 0.65 ms), `kai-2 :8082` (3.08 ms), `enso :8080` (4 models, 3.74 ms).
- **Automated External Synthetic Qualify (`2026-12-17T09:45:41Z`, `15.71 s`):** **`19/19` checks PASS, `0` critical failures** (`api.hanzo.ai/v1/health` 90.09 ms, `hanzo.ai/login` 120.81 ms, `hanzo.app/login` 128.68 ms, `git.hanzo.ai` Hanzo Factory 235.30 ms, commerce warm catalog **177.84 / 218.59 ms** p50/p95).
- **Public Edge Spot-Checks (`09:57–10:00Z`, `200 OK` TTFB p50):** `api.hanzo.ai/healthz` 98.9–168.9 ms, `api.hanzo.ai/readyz` 99.2–141.3 ms, `hanzo.ai/login` 150.8–187.6 ms, `hanzo.app/login` 197.8–223.8 ms, `explore.lux.network` 175.9–179.1 ms, `explore.zoo.network` 178.7–221.0 ms, `markets.lux.network` 164.8–204.7 ms, `bridge.lux.network` 172.4–184.3 ms *(transient `502`/`503` observed in this window while concurrent SQL/KV HA failover qualification was active)*.

---

## 4. Hardware MicroVM (`hanzoai/vm`), Object Storage (`hanzoai/s3`), and Keeper (`LP-0400`)

| Subsystem & Source | Hardware / Scope | Verified Result |
|---|---|---|
| `hanzo-vm 2.1.0` (`hanzoai/vm#8`) | `dgx` ARM64 KVM (`n=100`, 2 vCPU / 1 GiB / 4 GiB, 0 fail) | Cold **177.6 ms** p50 (p95 209.0), disk checkpoint **166.9 ms**, pause/resume **0.77 ms** |
| `hanzo-vm 2.1.0` (`hanzoai/vm#8`) | `evo` x86_64 Cloud Hypervisor (`n=100`, 0 fail) | Cold **250.4 ms** p50 (p95 284.4), **memory restore 38.9 ms** p50 (`6.4×`), pause/resume **3.38 ms** |
| Portable S3 Suspend (`hanzoai/vm#9`) | `evo` / `dgx` (`136/136` tests, AES-256-GCM + `If-None-Match:*`) | Flush `c=8` **1.92×** faster (`806.4 ms`); 6-way race **1 winner**; S3 hydrate -> live ready **27.1 ms** (warm **30.2 ms**) |
| Hanzo S3 (`hanzoai/s3#76`, `#77`) | ARM64 NVMe & `/dev/shm` tmpfs (8-way PUT) | 3-node soak **0.22 s** (100% SHA-256), idle **0.0047–0.0073 cores**; 8 MiB NVMe **960.1 MB/s** (`3.05×`), tmpfs **1,271.3 MB/s**, 16 MiB 2-vol **921.1 MB/s** (`4.14×`), GW CPU **-69%** |
| Hanzo S3 Quasar BFT-4 (`hanzoai/s3#78`, `#79`) | Pure-PQ `ML-KEM-1024 + ML-DSA-65` (`zap-proto v1.9.7`, `ha v1.1.3`) | **41.26 ms/op** fenced allocations, HTTP `503` on quorum loss, `12/12` `TestQuasar` PASS *(live `010` cutover **HELD**)* |
| `LP-0400` Keeper Adapter (`hanzoai/node#121`) | 3-node `hanzod ha-serve` Quasar + 2 Datastore `26.6.1` replicas | **`24/24` `ha::tests`** + **`8/8` live shadow `ReplicatedMergeTree` PASS** (zero NuRaft; live cutover **HELD**) |
