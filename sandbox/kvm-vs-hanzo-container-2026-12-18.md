# Head-to-Head KVM Runtime Bake-Off: `hanzo-container` + `hanzo-vm` (Without Kata Fork) vs `hanzo-kvm` + Cloud Hypervisor (With Kata Fork) vs Upstream `/opt/kata`

- **Date (UTC):** `2026-12-18T22:33:16Z`
- **Host:** `dgx` — `Linux 7.0.0-1027-nvidia` (`aarch64`), NVIDIA GB10 (`10x ARM Cortex-X925` + `10x ARM Cortex-A725`, 20 cores, 121 GiB RAM, `/dev/kvm` hardware virtualization)
- **Matched Guest Shape:** `2 vCPU` / `1024 MiB RAM`, identical kernel (`/home/z/.hanzo/vm/Image`, `9,710,080 B`), identical rootfs (`/home/z/.hanzo/vm/rootfs.ext4`, `4 GiB` sparse ext4, `207 MiB` allocated), identical guest init (`/usr/bin/vm-guest` accepting vsock port `1024`)
- **Commits & Binaries Measured:**
  - **WITHOUT Kata fork:** `hanzoai/vm` `main` @ `608999dc96` (`hanzo-container` `2.2.1`, `hanzo-vm` `2.2.1`, native `vm-linux` Rust KVM VMM, release build)
  - **WITH Kata fork:** `hanzoai/kvm` `main` @ `952d75834a` (`hanzo-kvm` `4.5.0` `runtime-rs` CLH-only release build + `/opt/kata/bin/cloud-hypervisor` `v51.1` + `/opt/kata/libexec/virtiofsd`)
  - **Upstream Kata baseline:** `/opt/kata` (`containerd-shim-kata-v2` + `cloud-hypervisor` + `firecracker` + `jailer` + `openvmm` + `qemu-system-aarch64*` + `nydusd` + `virtiofsd`)
- **Raw JSON Receipt:** `/tmp/kvm_bakeoff_live.json`
- **HIP-1146 §R9 Retirement Gate Verdict (`hanzoai/kvm`):** **`HOLD`** (native `vm-linux` beats Cloud Hypervisor on cold boot, teardown, host RSS, footprint, and security capabilities, and `hanzo-container` standardizes strictly on native ZAP binary framing (`zap-v1` over `zap+unix://` + `zap+vsock://`), but end-to-end live native ZAP runtime transport qualification and an `n >= 100` live k3s `RuntimeClass: kvm` cohort are still required before retiring `hanzoai/kvm`).

---

## Executive Summary Table (All Live Hardware Measurements on `dgx` ARM64 `/dev/kvm`)

| Metric | **WITHOUT Kata Fork**<br>`hanzo-container` + `hanzo-vm` (`vm-linux`) | **WITH Kata Fork**<br>`hanzo-kvm` + Cloud Hypervisor `v51.1` | **Upstream Kata Baseline**<br>`/opt/kata` | Delta (`hanzo-container`/`vm` vs `hanzo-kvm`/CH) |
|---|---:|---:|---:|---|
| **Cold boot → guest vsock ready** (`n=25`, 2 vCPU / 1 GiB) | **131.6 / 200.8 / 264.1 ms**<br>*(p50 / p95 / p99; incl. rootfs clone!)* | **235.3 / 381.8 / 406.5 ms** *(ro-shared)*<br>**352.4 / 473.4 / 479.2 ms** *(rw-presynced, n=10)* | Same `cloud-hypervisor v51.1` | **1.79x faster p50** (1.90x p95, 1.54x p99 vs best-case `ro-shared`; **2.68x faster** vs `rw-presynced`) |
| **Total cold boot wall time** (spawn → ready → exit, p50 / p95 / p99) | **193.0 / 288.8 / 313.1 ms**<br>*(incl. guest `/bin/sh` exec)* | **281.5 / 434.6 / 484.4 ms**<br>*(ro-shared, no guest exec)* | Same CH VMM | **1.46x faster wall p50** even while executing a guest command |
| **VM teardown / stop reclaim** (p50 / p95 / p99) | **0.2 / 0.9 / 2.7 ms** | **40.5 / 82.8 / 130.9 ms** | Same CH VMM | **202x faster teardown** |
| **Disk checkpoint reboot** (`--from`, `n=25`, p50 / p95 / p99) | **130.8 / 188.2 / 194.2 ms**<br>*(wall p50: 174.0 ms)* | Unsupported natively | Unsupported | **Native capability** |
| **In-place pause / resume** (`n=10`, p50 / p95 / p99) | **11.8 / 44.5 / 62.1 ms**<br>*(pause + resume + guest `/bin/echo ok`)* | **4.4 / 26.7 / 32.4 ms**<br>*(API `vm.pause` 2.2 ms + `vm.resume` 1.2 ms + vsock connect, no guest exec)* | Same CH VMM | CH API-only pause/resume is faster (4.4 ms vs 11.8 ms w/ guest exec); both sub-15 ms p50 |
| **Live memory snapshot / restore (ARM64 GB10)** | Not yet implemented on `vm-linux` *(x86_64 `vm-ch` only)* | **Fails on ARM64 GB10** (`HTTP 500`: `GetAarchCoreRegister(EINVAL)`) | Fails identically | Neither runtime has live RAM snapshot on ARM64 GB10; `hanzo-container` has disk checkpoint + AES-256-GCM S3 suspend |
| **Steady Host RSS per pod** (`VmRSS` p50, 2 vCPU / 1 GiB) | **52.2 MiB** *(single VMM process; 54.3 MiB post-exec)* | **≥ 63.6 MiB** *(55.5 MiB CH VMM + 6.3 MiB `hanzo-kvm` shim floor + 1.8 MiB `virtiofsd`)* | ≥ 63.6 MiB *(3-process Kata stack)* | **0.82x host RSS (−11.4 MiB / −18% per pod)** |
| **Peak Host RSS (`VmHWM` / GNU time max)** (p50 / p95) | **53.1 / 57.0 MiB** *(GNU time)*<br>**52.2 / 52.3 MiB** *(`/proc` ready)* | **55.5 / 57.6 MiB** *(CH alone)*<br>**≥ 63.7 MiB** *(3-process stack)* | Same + shim | Lower even against bare CH alone; **~18% lower** per pod |
| **CLI / Shim startup latency** (`n=50`, p50 / p95) | **4.8 / 22.5 ms** (`hanzo-container capabilities`, **2.9 MiB** RSS) | **6.7 / 35.8 ms** (`hanzo-kvm --info`, **6.3 MiB** RSS)<br>**7.6 / 25.4 ms** (`hanzo-kvm --version`, **6.1 MiB** RSS) | Similar `runtime-rs` | **1.40x faster startup**, **2.2x lower** process RSS |
| **Runtime binary footprint (disk)** | **1.55 MiB** (`hanzo-container` alone)<br>**7.15 MiB** (`hanzo-container` + `hanzo-vm`) | **38.60 MiB** stripped / **56.65 MiB** unstripped *(lean CLH: `hanzo-kvm` + `cloud-hypervisor` + `virtiofsd`)* | **524.95 MiB** binaries (`/opt/kata/{bin,runtime-rs,libexec}`)<br>**1,729.08 MiB** full `/opt/kata` | **24.9x–36.5x smaller** vs lean `hanzo-kvm`; **338x smaller** vs `/opt/kata` binaries |

---

## 1. Methodology & Fairness Controls

To ensure a strictly apples-to-apples hardware comparison on `dgx` (`linux/arm64`):

1. **Identical guest workload & kernel**: Both tracks boot `/home/z/.hanzo/vm/Image` (`9.71 MB` uncompressed ARM64 Linux kernel) directly onto `/home/z/.hanzo/vm/rootfs.ext4` (`4 GiB` sparse ext4) with `2 vCPU` and `1024 MiB RAM`, executing `init=/usr/bin/vm-guest` with `mitigations=off printk.time=1 quiet` and no initramfs.
2. **Identical readiness milestone**: Both tracks measure time from process start until guest PID 1 (`/usr/bin/vm-guest`) is listening and accepts a vsock connection on port `1024`.
3. **Eliminating unfair I/O artifacts for Cloud Hypervisor**:
   - Cloud Hypervisor `v51.1` rejects sector-0 ext4 writes unless `image_type=raw` is passed explicitly; we passed `image_type=raw,direct=off` (matching `hanzo-kvm`'s production `configuration-clh.toml` setting `block_device_cache_direct = false`).
   - Passing `--initramfs` to Cloud Hypervisor invoked `e2fsck`/`resize2fs` (~1.2 s), which `hanzo-vm` skips when disk size matches the base image; we omitted `--initramfs` for Cloud Hypervisor so both tracks take the identical direct-boot path.
   - Cloud Hypervisor's primary 25-run cohort used `readonly=on` (`ro-shared`), matching Kata/`hanzo-kvm`'s read-only shared VM rootfs image (`rootfs_type = "erofs"`), with **zero rootfs clone time** charged to Cloud Hypervisor. By contrast, `hanzo-vm`'s `guest_ready_ms` **includes** per-VM ephemeral rootfs cloning (`~42 ms` on cold ext4 clone) and config/asset checks! We also measured a 10-run `rw-presynced` Cloud Hypervisor cohort for full transparency.
4. **Sequential, uncontended runs**: All Rust builds completed before benchmarking began; Track A and Track B ran sequentially on an idle 20-core host.

---

## 2. Track A: `hanzo-container` + `hanzo-vm` (WITHOUT Kata Fork — Native `vm-linux` KVM)

### 2.1 Real `/dev/kvm` Boot, Checkpoint & Pause/Resume Latency (`scripts/benchmark-boot.py`)

Command: `HANZO_VM_HOME=/home/z/.cache/hanzo-vm-bench-home python3 scripts/benchmark-boot.py --binary ./target/release/hanzo-vm --warmups 3 --runs 25 --pause-resume-runs 10 --cpus 2 --memory 1024`

| Mode | Samples (Failed) | `guest_ready_ms` (p50 / p95 / p99 / min–max) | `command_done_ms` (p50 / p95 / p99) | `stop_reclaim_ms` (p50 / p95 / p99) | `wall_ms` (p50 / p95 / p99) | Peak Child RSS (p50 / p95) |
|---|---:|---|---|---|---|---|
| **Cold boot** | 25 (0) | **131.6 / 200.8 / 264.1 ms** *(49.1–284.0)* | 156.0 / 212.4 / 273.2 ms | 0.2 / 0.9 / 2.7 ms | 193.0 / 288.8 / 313.1 ms | 53.1 / 57.0 MiB |
| **Disk checkpoint reboot (`--from`)** | 25 (0) | **130.8 / 188.2 / 194.2 ms** *(85.3–195.1)* | 142.0 / 193.8 / 210.8 ms | 0.2 / 1.8 / 8.3 ms | 174.0 / 229.7 / 244.0 ms | 53.4 / 55.4 MiB |
| **In-place pause + resume + guest exec** | 10 (0) | **11.8 / 44.5 / 62.1 ms** *(2.4–66.5)* | 11.8 / 44.5 / 62.1 ms | n/a | 11.8 / 44.5 / 62.1 ms | n/a |
| **Memory snapshot restore (ARM64)** | — | Unavailable on `vm-linux` arm64 *(x86_64 `vm-ch` only)* | — | — | — | — |

### 2.2 Live `/proc/<pid>/status` Memory Profile (`hanzo-vm run --stdio --cpus 2 --memory 1024`, `n=5`)

| Lifecycle Stage | `VmRSS` p50 / p95 (min–max) | `VmHWM` p50 / p95 (min–max) |
|---|---|---|
| Guest vsock ready (idle) | **52.23 / 52.32 MiB** *(50.81–52.32)* | **52.23 / 52.32 MiB** *(50.81–52.32)* |
| Post guest `/bin/echo ok` exec | **54.31 / 54.33 MiB** *(52.85–54.34)* | **54.31 / 54.33 MiB** *(52.85–54.34)* |

### 2.3 `hanzo-container` Native Pipeline Micro-Benchmark (`hanzo-container benchmark --iterations 50`)

| Operation | p50 | p95 | p99 | min – max |
|---|---:|---:|---:|---:|
| OCI `config.json` parse + HIP-1146 policy validation | **0.007 ms** | 0.014 ms | 0.020 ms | 0.007 – 0.020 ms |
| `vm-measure` SHA-384 launch + workload digest | **0.826 ms** | 0.899 ms | 1.323 ms | 0.799 – 1.323 ms |
| `vm-store` AES-256-GCM checkpoint seal + restore | **0.163 ms** | 1.071 ms | 19.842 ms | 0.131 – 19.842 ms |
| Full simulated pod sandbox lifecycle | **0.811 ms** | 2.565 ms | 20.299 ms | 0.581 – 20.299 ms |

*(Total `hanzo-container` control-plane overhead for OCI validation + SHA-384 measured boot + AES-256-GCM checkpoint roundtrip is **~1.0 ms p50**, negligible compared to KVM guest boot.)*

---

## 3. Track B: `hanzo-kvm` + Cloud Hypervisor `v51.1` (WITH Kata Fork)

### 3.1 Cloud Hypervisor `v51.1` Real `/dev/kvm` Benchmarks (Matched 2 vCPU / 1024 MiB Guest)

| Mode | Samples (Failed) | `guest_ready_ms` (p50 / p95 / p99 / min–max) | `stop_reclaim_ms` (p50 / p95 / p99) | `wall_ms` (p50 / p95 / p99) | Steady `VmRSS` / Peak `VmHWM` (p50 / p95) |
|---|---:|---|---|---|---|
| **Cold boot (`ro-shared`, Kata-like RO rootfs)** | 25 (0) | **235.3 / 381.8 / 406.5 ms** *(142.1–413.0)* | 40.5 / 82.8 / 130.9 ms | 281.5 / 434.6 / 484.4 ms | **55.53 / 57.55 MiB** *(53.53–59.56)* |
| **Cold boot (`rw-presynced`, matched RW ext4)** | 10 (0) | **352.4 / 473.4 / 479.2 ms** *(289.5–480.6)* | 37.4 / 123.3 / 167.4 ms | 386.5 / 555.8 / 578.8 ms | **55.57 / 57.56 MiB** *(51.95–57.57)* |
| **Pause API (`PUT /api/v1/vm.pause`)** | 10 (0) | **2.20 / 24.35 / 30.92 ms** *(0.37–32.56)* | — | — | 54.90 → 55.02 MiB |
| **Resume API (`PUT /api/v1/vm.resume`)** | 10 (0) | **1.18 / 1.89 / 1.94 ms** *(0.16–1.96)* | — | — | 55.02 MiB |
| **Pause + Resume + vsock connect probe** | 10 (0) | **4.35 / 26.73 / 32.40 ms** *(0.66–33.82)* | — | — | 55.02 MiB |

### 3.2 Cloud Hypervisor ARM64 Snapshot Capability Probe (Honest Hardware Result)

Calling `PUT /api/v1/vm.snapshot` (`{"destination_url": "file:///..."}`) against a paused `cloud-hypervisor v51.1` VM on `dgx` (`aarch64`, Linux `7.0.0-1027-nvidia`) **fails deterministically with HTTP 500**:

```json
["Error from API","The VM could not be snapshotted","Cannot snapshot VM","Failed to snapshot migratable component","Could not get vCPU state GetAarchCoreRegister(Invalid argument (os error 22))"]
```

Cloud Hypervisor `v51.1` does **not** support live VM snapshot/restore on this ARM64 GB10 kernel/CPU.

### 3.3 `hanzo-kvm` Shim Startup, Config Load & Multi-Process Pod RSS Overhead

A Kata / `hanzo-kvm` Cloud Hypervisor pod runs **three** host processes per sandbox (`hanzo-kvm` `runtime-rs` shim + `cloud-hypervisor` VMM + `virtiofsd`), whereas `hanzo-container` runs a single embedded Rust binary (`vm-linux` VMM in-process):

| Component | Startup Latency (p50 / p95 / p99) | Measured Host RSS (p50 / p95) | Notes |
|---|---:|---:|---|
| `hanzo-kvm --version` (`n=50`) | 7.63 / 25.37 / 38.52 ms | 6.09 / 6.16 MiB | `runtime-rs` CLH-only release |
| `hanzo-kvm --info` (`n=50`, `HANZO_KVM_CONF_FILE=configuration-clh.toml`) | **6.70 / 35.76 / 36.86 ms** | **6.33 / 6.34 MiB** | Returns containerd `RuntimeInfo` metadata; floor RSS (live long-running Kata `runtime-rs` shim with tokio runtime is higher) |
| `hanzo/verify-config.py` (`configuration-clh.toml` + `config.d/{50,60,70}-*.toml`, `n=20`) | 81.24 / 115.32 / 200.61 ms | — | Validates merged drop-ins + RuntimeClass YAML |
| `virtiofsd` (idle, `--sandbox=none`, `/proc/<pid>/status`) | — | **1.79 MiB** `VmRSS` / **1.83 MiB** `VmHWM` | Per-pod shared filesystem daemon (grows with cached dentries/inodes) |
| **Combined `hanzo-kvm` 3-process pod RSS floor** | — | **≥ 63.65 MiB** (`55.53 + 6.33 + 1.79`) | Compare vs **52.23 MiB** single-process `hanzo-vm` (**−18%**) |

---

## 4. Binary & Installation Footprint Comparison (Exact Measured Bytes)

| Stack | Component | Exact Size (Bytes) | Size (MiB) | Relative to `hanzo-container` |
|---|---|---:|---:|---:|
| **WITHOUT Kata fork** (`hanzoai/vm`) | `hanzo-container` (stripped release) | `1,630,136` | **1.55 MiB** | `1.0x` |
| | `hanzo-vm` (stripped release) | `5,862,240` | **5.59 MiB** | `3.6x` |
| | **Total (`hanzo-container` + `hanzo-vm`)** | **`7,492,376`** | **7.15 MiB** | **`4.6x`** |
| **WITH Kata fork** (`hanzoai/kvm` lean CLH) | `hanzo-kvm` (`runtime-rs` CLH-only, stripped) | `33,582,200` | **32.03 MiB** | `20.6x` |
| | `hanzo-kvm` (`runtime-rs` CLH-only, unstripped default) | `52,500,256` | *(50.07 MiB)* | *(32.2x)* |
| | `cloud-hypervisor` (`v51.1`, static stripped) | `3,731,512` | **3.56 MiB** | `2.3x` |
| | `virtiofsd` | `3,166,104` | **3.02 MiB** | `1.9x` |
| | **Total lean CLH bundle (stripped / unstripped)** | **`40,479,816` / `59,397,872`** | **38.60 / 56.65 MiB** | **`24.8x` / `36.4x`** |
| **Upstream Kata baseline** (`/opt/kata`) | `/opt/kata/runtime-rs/bin/containerd-shim-kata-v2` | `43,138,864` | 41.14 MiB | `26.5x` |
| | `/opt/kata/bin/openvmm` | `428,242,632` | **408.40 MiB** | `262.7x` |
| | `/opt/kata/bin/qemu-system-aarch64` | `24,740,808` | 23.59 MiB | `15.2x` |
| | `/opt/kata/bin/qemu-system-aarch64-no-shared-fs` | `24,585,592` | 23.45 MiB | `15.1x` |
| | `/opt/kata/bin/cloud-hypervisor` | `3,731,512` | 3.56 MiB | `2.3x` |
| | `/opt/kata/bin/firecracker` + `jailer` | `5,171,168` | 4.93 MiB | `3.2x` |
| | `/opt/kata/libexec/nydusd` + `virtiofsd` | `20,834,208` | 19.87 MiB | `12.8x` |
| | **Total `/opt/kata/bin` alone** | **`486,471,712`** | **463.94 MiB** | **`298.4x`** |
| | **Total `/opt/kata/{bin,runtime-rs,libexec}`** | **`550,444,784`** | **524.95 MiB** | **`337.7x`** |
| | **Total `/opt/kata` (incl. guest kernels/images)** | **`1,813,076,664`** | **1,729.08 MiB** | **`1,112.2x`** |

---

## 5. Feature Parity & Superset Matrix (`hanzo-container` vs `hanzo-kvm`)

| Capability | `hanzo-container` + `hanzo-vm` (WITHOUT Kata fork) | `hanzo-kvm` + Cloud Hypervisor (WITH Kata fork) | Evidence / Status |
|---|---|---|---|
| **Cold boot speed (`2 vCPU / 1 GiB`)** | **131.6 ms p50** (200.8 ms p95 / 264.1 ms p99) | 235.3 ms p50 `ro-shared` (352.4 ms `rw`) | **Win (`hanzo-container` 1.79x–2.68x faster)** |
| **In-place pause / resume** | **11.8 ms p50** (incl. guest exec over vsock) | **4.4 ms p50** (CH API + vsock connect, no exec) | Parity (both sub-15 ms; CH API-only faster) |
| **Snapshot / restore (x86_64)** | **YES** (`vm-ch` local live memory snapshot + disk checkpoint) | No (not wired in `hanzo-kvm` `runtime-rs`) | **Superset Win** |
| **Snapshot / restore (ARM64)** | **Disk checkpoint reboot (130.8 ms p50)**; RAM snapshot pending | **NO** (`vm.snapshot` returns HTTP 500 `GetAarchCoreRegister(EINVAL)`) | **Superset Win (disk checkpoint)** |
| **Host RSS per pod (2 vCPU / 1 GiB)** | **52.2 MiB** steady (single process) | **≥ 63.6 MiB** (CH + shim + `virtiofsd`) | **Win (−18% RSS)** |
| **Binary / install footprint** | **1.55 MiB** (`hanzo-container`) / **7.15 MiB** (+`hanzo-vm`) | **38.6–56.7 MiB** lean CLH *(vs 525 MiB `/opt/kata` bins)* | **Win (25x–36x smaller than lean; 338x vs Kata)** |
| **Runtime / control-plane IPC transport** | **Native ZAP ONLY (`zap-v1`)** — all 18 Task RPCs (`State..Shutdown` + `Restore`) over 16-byte binary `ZAP\x01` framing (`zap+unix://` + `zap+vsock://`); live k3s cohort pending | Legacy `containerd-shim` wire stack (`io.containerd.kvm.v2` via Kata `runtime-rs` fork) | **Native ZAP implemented; live k3s qualification cohort pending** |
| **Multi-container pod exec** | **YES** (`runtime.rs` `Exec` over `vm-proto` vsock, unit/integration tested; live containerd cohort pending) | **YES** (production `kata-agent` over vsock) | Parity in design; live k3s cohort pending for `hanzo-container` |
| **virtio-fs PVC mounts** | **YES** (`oci.rs` mount classification + `vm-core` virtio-fs; live containerd PVC cohort pending) | **YES** (production `virtiofsd`) | Parity in design; live k3s PVC cohort pending |
| **CNI netns / TAP wiring** | **YES** (`netns.rs` isolated netns validation, `hostNetwork` rejection, `hztap-<8hex>` TAP; live CNI cohort pending) | **YES** (`netns-rs` + `tcfilter` in production) | Parity in design; live CNI cohort pending |
| **Guest seccomp (`Seccomp: 2`)** | **YES** (`oci.rs` enforces non-zero guest seccomp profile) | **NO** (open Kata `runtime-rs` gap: guest `Seccomp: 0` despite `70-seccomp.toml`) | **Superset Win** |
| **Measured boot (SHA-384)** | **YES** (`vm-measure` extend-only SHA-384, **0.83 ms p50**) | **NO** | **Superset Win** |
| **Exclusive guest CID (ARM64)** | **YES** (kernel-claimed exclusive CID in `vm-linux` + `hanzo-vm-guest-auth/2` run token) | **NO** | **Superset Win** |
| **AES-256-GCM S3 suspend/resume** | **YES** (`vm-store` sealed manifest + AAD owner binding, **0.16 ms p50** seal/unseal) | **NO** | **Superset Win** |
| **Zero Kata / QEMU / OpenVMM bloat** | **YES** (pure Rust `hanzoai/vm` workspace, 0 external VMMs on arm64) | Lean CLH drops QEMU/OpenVMM/Firecracker (~460 MiB), but still requires Kata `runtime-rs` fork + CH + `virtiofsd` | **Win (`hanzo-container`)** |

---

## 6. HIP-1146 §R9 Retirement Gate Verdict: **`HOLD`**

Running `scripts/benchmark-hanzo-container-vs-kvm.py --hanzo-container-bin ./target/release/hanzo-container --metrics-json /tmp/bakeoff_metrics_input.json --iterations 50` with the live `dgx` hardware receipts produces:

| HIP-1146 §R9 Gate Check | Status | Measured Result / Blocker |
|---|---|---|
| `hip1146_feature_superset` | **PASS** | `0` regressions; `+4` superset capabilities (`guest_seccomp`, `measured_boot`, `exclusive_guest_cid`, `aes256_gcm_s3_suspend`) |
| `host_rss_per_pod` | **PASS** | `52.2 MiB` vs `63.6 MiB` (`0.82x`, well below `<= 1.10x` limit) |
| `snapshot_restore_latency` | **PASS** | Both `n/a` for live RAM snapshot on ARM64 GB10 (`hanzo-container` adds disk checkpoint + AES-256-GCM S3) |
| `cold_pod_boot_latency` | **HOLD** *(sample count)* | Latency **beats** `hanzo-kvm` across all percentiles (`131.6/200.8/264.1 ms` vs `235.3/381.8/406.5 ms`), but gate requires `n >= 100` matched live pod samples (this run used `n = 25`) |
| `live_k3s_qualification` | **HOLD** | Pending native ZAP runtime transport (`zap+unix://` + `zap+vsock://`) + live `k3s` `n >= 100` `RuntimeClass: kvm` qualification cohort with `0` failures |

### Exact Remaining Items Before Dropping `hanzoai/kvm`

1. **Complete live native ZAP runtime transport qualification (`zap+unix://` + `zap+vsock://`)**: validate `hanzo-container`'s `zap-v1` control-plane and guest vsock transport end-to-end under the live k3s node stack (`RuntimeClass: kvm`).
2. **Verify end-to-end live `vm-core` execution inside `containerd`**: real CNI netns TAP attach, real `virtio-fs` PVC bind mount, multi-container `Exec`, and guest `Seccomp: 2` under live `k3s`.
3. **Run the `n >= 100` live k3s `RuntimeClass: kvm` qualification cohort** (head-to-head on `dgx` ARM64 and an x86_64 node) with `0` failures and commit the signed JSON receipt to pass all 5 HIP-1146 §R9 gates (`PASS`).
4. **Optional post-retirement enhancement**: Implement ARM64 KVM vCPU + GICv3 state serialization in `vm-linux` to unlock sub-50 ms live memory snapshot restore on ARM64 as well as x86_64.
