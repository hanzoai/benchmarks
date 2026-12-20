# Live Production Control-Plane Footprint (`hanzo-cloud@208aff9c0`)

- **Captured (UTC):** `2026-12-20T06:54:59Z`
- **Dataset:** [`data/live-prod-footprint-208aff9c0.json`](data/live-prod-footprint-208aff9c0.json) (`SHA-256: 63cf3ca3ea5cb2d5a9e0e813f817d8299124f1d7f6ea608513480e64e0265cf1`)
- **Revision:** `208aff9c026138268f476602da7b196337ff0877`
- **Interactive Sheet:** <https://hanzo.ai/benchmarks#infrastructure>

## Summary

Live 3-replica production `hanzo-cloud` cluster footprint before vs. after subprocess consolidation (`sha-208aff9c0`):

| Service (Live Replicas) | Before | After (`sha-208aff9c0`) | Delta |
|---|---:|---:|---:|
| `hanzo-cloud` (3 replicas) | `6,163 MiB` (`1,468 + 2,613 + 2,082`) | **`2,381 MiB`** (`610 + 874 + 897`) | **`-61.4%` (`-3,782 MiB`)** |
| Child processes / `hanzo-cloud` pod | `22` | **`5`** | **`-77.3%`** |
| `hanzo-ingress` (3 replicas) | — | `2,175 MiB` (`975 mCPU`) | — |
| `pubsub` (3 replicas) | — | `527 MiB` (`190 mCPU`) | — |
| `hanzo-egress` (3 replicas) | — | `394 MiB` (`3 mCPU`) | — |
| `zt` (1 replica) | — | `219 MiB` (`3 mCPU`) | — |
| `kv` (3 replicas) | — | `114 MiB` (`52 mCPU`) | — |
| `hanzo-edge` (2 replicas) | — | `82 MiB` (`164 mCPU`) | — |
| `hanzo-enso` (2 replicas) | — | `57 MiB` (`4 mCPU`) | — |
| `hanzo-status` (2 replicas) | — | `46 MiB` (`2 mCPU`) | — |
| `hanzo-zen` (2 replicas) | — | `32 MiB` (`2 mCPU`) | — |
