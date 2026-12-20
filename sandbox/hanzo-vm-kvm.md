# `hanzoai/vm` KVM Hardware Isolation Measurements (`v2.2.1`, `7640ad4`)

- **Date (UTC):** `2026-12-20`
- **Source Repositories:** `hanzoai/vm` (`v2.2.1`, commit `7640ad4`, PRs `#8` & `#12`)
- **Interactive Sheet:** <https://hanzo.ai/benchmarks#infrastructure>

## Hardware `/dev/kvm` MicroVM Receipts (`n = 100` Timed Iterations, `10` Warm-ups, `0/100` Failures, `2 vCPU / 1024 MiB RAM`)

| Runtime / Platform | Mode | Ready p50 / p95 / p99 (ms) | Wall p50 / p95 (ms) | Stop Reclaim p50 (ms) | Peak Host RSS p50 (MiB) |
|---|---|---:|---:|---:|---:|
| `hanzo-vm` (`vm-ch`, x86_64 Linux 7.0 KVM + CH) | `cold` | `250.4 / 284.4 / 313.9` | `305.1 / 342.9` | `43.5` | `54.8` |
| `hanzo-vm` (`vm-ch`, x86_64 Linux 7.0 KVM + CH) | `disk_checkpoint_reboot` | `253.0 / 283.7 / 329.2` | `307.3 / 340.5` | `43.4` | `55.3` |
| **`hanzo-vm` (`vm-ch`, x86_64 Linux 7.0 KVM + CH)** | **`memory_snapshot_restore`** | **`38.9 / 45.2 / 48.6`** | **`91.6 / 108.9`** | **`28.9`** | **`56.8`** |
| `hanzo-vm` (`vm-ch`, x86_64 Linux 7.0 KVM + CH) | `in_place_pause_resume` | `3.38 / 4.37 / 7.66` | `3.38 / 4.37` | — | — |
| `hanzo-vm` (`vm-linux`, arm64 Linux 7.0 KVM) | `cold` | `177.6 / 209.0 / 229.7` | `238.0 / 282.8` | `0.1` | `48.9` |
| `hanzo-vm` (`vm-linux`, arm64 Linux 7.0 KVM) | `disk_checkpoint_reboot` | `166.9 / 188.8 / 199.3` | `226.3 / 250.6` | `0.1` | `49.2` |
| `hanzo-vm` (`vm-linux`, arm64 Linux 7.0 KVM) | `in_place_pause_resume` | `0.77 / 1.01 / 1.10` | `0.77 / 1.01` | — | — |
| `hanzo-container` (native ZAP `zap-v1`, arm64 `/dev/kvm`) | `cold_start` (vs CH `252.8/794.7/972.2`) | `239.7 / 485.4 / 578.5` | — | — | `49.78` (idle `46.59`) |
| `hanzo-container` (native ZAP `zap-v1`, arm64 `/dev/kvm`) | `warm_start` | `128.0 / 153.6 / 158.2` | — | — | `49.78` |
| `hanzo-container` (native ZAP `zap-v1`, arm64 `/dev/kvm`) | `pause` (vs CH `1.56/1.81/2.82`) | `0.14 / 0.37 / 0.71` | — | — | — |
| `hanzo-container` (native ZAP `zap-v1`, arm64 `/dev/kvm`) | `resume + echo ok` (vs CH `2.42/3.16/4.26`) | `1.27 / 3.07 / 16.12` | — | — | — |

## Context vs. Plain `runc` and Kata Containers

- **Plain `runc`:** Zero kernel isolation (shared host kernel across tenants); per-session container deployments (such as Centaur's 2-pod-per-agent layout) require stacking Kata Containers or gVisor for hardware/kernel boundaries.
- **Stock Kata Containers (`RuntimeClass` fixed overhead):** `kata-clh` reserves `1 vCPU + 2 GiB RAM` fixed overhead per pod; `kata-fc` reserves `1 vCPU + 6 GiB RAM` and omits `virtio-fs` (`shared_fs`), adding `200–600 GiB` of fixed hypervisor overhead across 100 isolated sandboxes.
- **`hanzo-vm` + `hanzo-container`:** Dedicated Linux guest kernel over `/dev/kvm` at `49.8–56.8 MiB` host RSS per microVM (~`35–40×` lower memory overhead than `kata-clh`), `38.9 ms` p50 live memory+device snapshot restore, native ZAP `zap-v1` Task RPCs (`zap+unix://` / `zap+vsock://`), SHA-384 measured boot, AES-256-GCM sealed checkpoints, and zero shared MITM CA keys inside guests.
- **Test Verification (`hanzoai/vm@7640ad4`):** `cargo test --locked` `204 passed, 0 failed` (8 ignored); Python harness tests `18/18 passed`.
