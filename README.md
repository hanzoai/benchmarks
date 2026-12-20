# hanzoai/benchmarks

[![Open in Hanzo](https://hanzo.app/badges/open-in-hanzo.svg)](https://hanzo.app/dev/open?repo=github.com/hanzoai/benchmarks&ref=main&action=open) [![Edit with Hanzo](https://hanzo.app/badges/edit-with-hanzo.svg)](https://hanzo.app/dev/open?repo=github.com/hanzoai/benchmarks&ref=main&action=edit)

Every benchmark for the Hanzo stack, in one repository, with the records they
produced. Clone it, run a lane, compare against the committed run.

- Interactive Benchmark Sheets: <https://hanzo.ai/benchmarks>
- Paper I — Vertical Composition: <https://papers.hanzo.ai/pdfs/vertical-composition.pdf>
- Paper II — ZAP Binary Transport: <https://papers.hanzo.ai/pdfs/zap-binary-transport.pdf>
- Paper III — Credential Isolation: <https://papers.hanzo.ai/pdfs/credential-isolation.pdf>
- Paper IV — LLM Stream Serving: <https://papers.hanzo.ai/pdfs/llm-stream-serving.pdf>
- Paper V — Cloud Data Services: <https://papers.hanzo.ai/pdfs/cloud-data-services.pdf>
- Engineering Report — Vertical Agentic Cloud (v3.1, 29 pp. PDF): <https://papers.hanzo.ai/pdfs/hanzo-vertical-agentic-cloud.pdf>

## Real-World Systems & Cross-Node Benchmarks (`2026-12-19` to `2026-12-20 UTC`)

1. [Turbo `hanzo-egress@dd0bc7c` (100% Pure-PQ) vs. Centaur `iron-proxy` (`1900m` 1:1 Parity)](gateways/egress-turbo/README.md) ([interactive sheet](https://hanzo.ai/benchmarks#infrastructure)) — **`1,503,484 ± 151,312 tok/s`** unpaced `C=256` (`1.70×` vs. Centaur `iron-proxy` `884.4k`, `2.99×` vs. prior `@570620a`), **`1,405,579 tok/s`** unpaced `C=64` (`1.75×`), **`830,698 tok/s`** paced `C=256` (wire-rate parity, lower median TTFT `16.31` vs. `17.26 ms`), all with strict Pure-PQ `MLKEM1024 + ML-DSA-65 + MLDSA65 + mlockall() + span=4 scrubbing (137.5× faster, 0 allocs) + JSONL audit (0 errors across 531,100 streams)`.
2. [100-Agent Live Scale Benchmark (`N = 0 → 100`): Centaur vs. Hanzo 3-Container Core](cloud/scale-100-agents/README.md) ([interactive sheet](https://hanzo.ai/benchmarks#infrastructure)) — Hanzo 3-container Core (`3` pods `O(1)`, `281.2 MiB` peak RSS / `319.5 MiB` peak WS, `+0.89 MiB`/agent, `1.17 ms` `N=1` / `30.15 ms` `N=100` `MLDSA65` spawn, `~5 s` teardown) vs. Paradigm Centaur (`208` pods `O(N)`, `849` K8s objects, `4,242.0 MiB` peak RSS / `7,053.3 MiB` peak WS `22.1×`, `+67.38 MiB`/agent `75.7×`, `19.55 s` / `277.33 s` spawn, `>245 s` teardown; identical remote LLM shedding at `N=100` burst disclosed).
3. [`hanzoai/vm` KVM Hardware Isolation (`v2.2.1`)](sandbox/hanzo-vm-kvm.md) — Dedicated guest kernel over `/dev/kvm`: **`38.9 ms`** p50 live memory+device snapshot restore, **`49.8–56.8 MiB`** host RSS (`n=100`, `0` failures), `0.14 ms` pause / `1.27 ms` resume vs. plain `runc` (zero kernel isolation) or Kata `kata-clh`/`kata-fc` (`2–6 GiB` fixed overhead per pod).
4. [3-Container Pure-PQ ZAP Hanzo Cloud (`CLOUD_PLUGINS=iam,ai`) vs. Centaur (`4 vCPU / 4 GiB`)](cloud/pq-zap-3c-vs-centaur/README.md) & [Live 3-Replica Prod Footprint (`sha-208aff9c0`)](cloud/prod-footprint/README.md) — Core 3-container profile idles at **`151.2 MiB` RSS** (`-42.2%` vs. warmed Centaur, `1.0 s` boot), **`2,152.7 ops/s`** (`p99 71.7 ms`) steady `MLDSA65` ZAP session; live 3-replica production `hanzo-cloud` dropped `6,163 → 2,381 MiB` (`-61.4%`, `22 → 5` child procs `-77%`).
5. [100% Internal Pure-PQ ZAP Full-Stack Cloud](cloud/pure-pq-zap-cloud/README.md) ([interactive sheet](https://hanzo.ai/benchmarks#infrastructure)) — 8/8 verified `MLKEM1024 + ML-DSA-65` internal hops (`0` internal HTTP/JSON RPCs), `101.5 TPS` at `C=64` (`195.1 ms` p50), `289.8 MiB` idle RSS across 8 pods, `132.8 TPS/GiB` peak, `99.9%` 3-hop unpaced streaming parity (`488.2k` vs. `488.8k tok/s`), `0` errors across `372,669` verified streams.
6. [Complete Paradigm Centaur (`v2026.12.18`, 12 Containers) vs. Complete Hanzo (9 Containers)](cloud/fullstack-vs-centaur/complete/README.md) ([4-service subset](cloud/fullstack-vs-centaur/README.md) · [portable harness](cloud/fullstack-vs-centaur/complete/harness/)) — Full chart deployment (`4` CRDs, `73` Postgres migrations, `4 vCPU / 4 GiB` cap): Centaur leads high-concurrency 1-hop classical MITM streaming (`844.8k` paced / `884.4k` unpaced vs. Hanzo 2-hop Pure-PQ `389.0k` / `387.7k tok/s`), control-plane `C=64` (`2,634` vs. `459` `/readyz` / `117` `/v1/models` ops/s), and idle RSS (`100.9`/`261.5` vs. `494.8 MiB`); Hanzo leads `C=1` latency (`3.95 / 5.49 ms` vs. `4.07 / 7.15 ms`), cached cold boot (`8.0 s` vs. `12.0 s` + `14 s` CRD Job + 73 migrations + `slackbotv2` CrashLoop), cluster blast radius (`0` vs. `4` CRDs / `3` ClusterRoles), Pure-PQ mTLS 1.3 + `mlockall()` + `0` provider keys, and full data-plane scope.
7. [6-Step FrameEnd Ablation (Exp 1)](gateways/frameend-ablation/README.md) — Randomized `10 × 20 s` isolation of `c1_original` through `c6_complete` (`0` errors): `c2` (`FrameEnd` drain) cuts egress PQ handshakes `1.000 -> 0.000` at `C=1` (`84.1k -> 270.7k tok/s` at `C=64`); `c3` (`ALPN zap-stream/1` mux) cuts `C=256` TTFT p99 `3,803 -> 391 ms`; `c4` (outbound HTTP pool `1024`) lifts `C=256` to `653.1k tok/s`; open-loop `1,000 req/s` CO check achieves `999.5 req/s` (`0` errors).
8. [Production `hanzoai/egress@8243872d` vs. Relay Harness (Exp 2)](gateways/egress-production/README.md) — Unmodified `cmd/egress` with `mlockall()`, `readOnlyRootFilesystem`, ES256 JWKS, PQ-age sealing, and secret scrubbing reaches `852.8k ± 6.7k tok/s` on `/v1/route/` at `C=256` (`93.0%` parity with `916.7k` relay harness, `0` errors), `578.5k tok/s` on uncached per-call `/v1/relay`, and enforces `inflightWho=16` HTTP 429 on single-principal saturation.
9. [Architecture vs. Transport — Controlled Same-Language Go (Exp 3)](cloud/architecture-vs-transport/README.md) — Identical 6 Go control-plane components across `sep-http`, `sep-zap`, and `embedded-zap`: collapsing 6 pods into 1 cuts control-plane RAM by `63%–69%` (`29.9` vs. `81.6`/`97.8 MiB` mean), cuts CPU by `54%–60%` (`114 m` vs. `248 m`/`287 m`), and removes ~`1.2 ms` of IAM/Authz hop latency, while Amdahl shared-storage fsync dominates `C=8..32` total turn latency.
10. [Conditional Scaling Efficiency `N = 1, 2, 3` (Exp 4)](cloud/scaling/README.md) — Envoy `ROUND_ROBIN` across `1–3` physical hosts confirms sub-linear efficiency `eta(N) = 0.100–0.600` (`C=32, 64`) under the shared backing-service bound `T(N) <= min(N * T(1), T_storage, T_network, T_shared)`.
11. [Hanzo Vertical Agentic Cloud vs. 11-Container Reference OSS Stack](cloud/vertical-stack-vs-oss/README.md) ([interactive sheet](https://hanzo.ai/benchmarks/vertical-cloud-vs-oss)) — Single bare-metal server (`56 vCPU / 62 GiB`) cross-host switched LAN exercising all 8 cloud layers (`6,920` verified turns, `442,880` SSE chunks, `907 MB` S3 bytes, `0` errors): `84.6%` less idle memory (`818 MiB` vs. `5,313 MiB`), `3.47×` higher mean TPS/GiB at `C=64` (`19.02` vs. `5.49`), `2.43×` TPS and `90.8%` lower p99 at `C=8`, LiteLLM `12×` OOMKill at `2 GiB`, `4/4` vs. `0/4` security checks.
12. [Hanzo ZAP-Native Control & AI Streaming (`v1.9.9` Pure-PQ mTLS 1.3) vs. gRPC Service Mesh & HTTP/1.1 JSON/SSE](transport/zap-v199-crossnode/README.md) ([interactive sheet](https://hanzo.ai/benchmarks/zap-pure-pq-transport)) — Physical switched LAN (`5` trials ± `95% CI`, `ML-KEM-1024 + ML-DSA-65`, `6/6` PQ gate): `2.43M tok/s` at `C=256` (`3.56×` vs. gRPC, `6.01×` vs. SSE, `99.1%` less server heap, `0 µs` GC), `79,850 RPS` unary `64 B C=128` (`89.1%` lower p99.9 vs. gRPC), and `39,298` achieved RPS (`0` drops) on `40k RPS` open-loop Poisson load.
13. [AI Gateways Head-to-Head & `zap-proto.io/go v1.9.10` Pooled Pure-PQ](gateways/README.md) — Pre-fix `v1.9.9` vs. post-fix `v1.9.10` (`797k` tok/s `C=64` Full Stack, `936k` tok/s `C=256` Egress relay, `1.51M` tok/s unpaced) vs. Envoy `v1.33` + `ext_proc`, Paradigm Centaur `iron-proxy`, Bifrost `v2.9.2`, Portkey `v1.15.2`, and LiteLLM `v1.114.2` (`OOMKilled` at `C=256`).
14. [Cross-Host Data Plane: Hanzo S3 vs. MinIO & Hanzo PubSub vs. NATS](dataplane/s3-pubsub/README.md) — Paper V `10 × 20 s` RCBD S3 baseline (`2.78×`/`2.47×` `C=1`, wire-rate tie `4 MiB`, `0.51×`/`0.35×` single-conn `C=16/64`), `hanzoai/s3#89` (`abecf3bb`) optimization receipts (`5.34×–15.90×` local PUT, `2.52×` cross-host `4 KiB GET C=64`, `8.33×` `LIST C=16`, `1.91×` `STAT C=64`, `0` errors), and durable JetStream Pub+Ack (`1.08×` `256 B C=1`, `1.43×` `4 KiB C=16`, `0.51×`/`0.61×` gap at `256 B C=16/64`).

## Two kinds of measurement, and they answer different questions

**Lanes** — one directory per claim, at the root. What a thing costs, measured,
with a control beside it. `fleet/` `goroutine/` `sandbox/` `cipher/` `egress/`
`self/` `transport/` `pricing/`. The tables and
what each one found are in **[MEASURED.md](MEASURED.md)**; what competitors
publish, and where it was read from, is in **[naive.md](naive.md)**.

**Sovereign Quasar Cloud fleet benchmarks (`2026-12-17 UTC`)** — live 5-node
tri-brand Quasar PQ mesh (`v0.6.6`), native Explorer/AMM/DEX/Bridge APIs,
local inference (`kai-2`/`zen7`), `hanzo-vm 2.1.0` KVM/Cloud Hypervisor
measurements, `hanzoai/s3` NVMe/tmpfs/BFT-4 benchmarks, and `LP-0400` Keeper
shadow qualification (with explicit held-cutover status) are recorded in
**[FLEET-QUASAR-2026-12-17.md](FLEET-QUASAR-2026-12-17.md)**.

**Load and scale** — `cloud/` Go property benchmarks, `k3s/` an integration
harness that stands the real StatefulSet up, plus `bench-agents/`
`bench-inference/` `bench-serialize/` `bench-blockchain/`. Written up in
**[LOAD.md](LOAD.md)** and [METHODOLOGY.md](METHODOLOGY.md).

## Does this checkout work

```bash
make check                          # or: bash check.sh
CLOUD_SRC=/path/to/cloud make check # including the four that build the binary
```

Ten lanes, in the order that needs the least, so the first failure names the
smallest missing piece. A lane whose data nobody has fetched is **skipped** and
says which command fetches it — a green over four silent skips is the same green
a broken suite prints, so it counts them separately.

## Run one

```bash
node fleet/fleet.mjs /tmp/fleet     # 1M dormant agents: bytes, write rate, resume
cd goroutine && go build -o /tmp/g . && /tmp/g
node sandbox/sandbox.mjs            # V8 context, isolate, hanzo-vm
node pricing/pricing.mjs            # what a call costs and what it could charge
bash transport/run.sh               # what an agent pays per call, per transport
bash self/run.sh                    # build it, boot it, ask each transport
bash cipher/run.sh                  # write a value, look for it on the disk
bash egress/run.sh                  # what leaves the machine
```

`BENCH_JSON=out.json` on any lane writes its rows to a file as well as the
terminal.

## What you need

Node 20+ and Go for everything.

**Four lanes build the cloud binary** — `self`, `egress`, `cipher`, `transport`
— because they measure a binary rather than a library. They look for the source
next to this repo, then at `~/work/hanzo/cloud`:

```bash
git clone https://github.com/hanzoai/cloud ../cloud
CLOUD_SRC=/path/to/cloud bash self/run.sh    # or name it outright
```

They do not clone it for you. A benchmark that fetches its own subject decides
which revision you measured.

## Where a number came from

Lanes that measure time print their host, because they have to — the same lane
reads about twice as fast on an M4 Max as on an M1 Max. Frozen configurations
carry a digest of the engine files that decide their rows, so an edit to the
engine is visible against the record rather than silent. Commit hashes were
tried first and did not survive a rebase.
