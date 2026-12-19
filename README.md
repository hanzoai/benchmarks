# hanzoai/benchmarks

[![Open in Hanzo](https://hanzo.app/badges/open-in-hanzo.svg)](https://hanzo.app/dev/open?repo=github.com/hanzoai/benchmarks&ref=main&action=open) [![Edit with Hanzo](https://hanzo.app/badges/edit-with-hanzo.svg)](https://hanzo.app/dev/open?repo=github.com/hanzoai/benchmarks&ref=main&action=edit)

Every benchmark for the Hanzo stack, in one repository, with the records they
produced. Clone it, run a lane, compare against the committed run.

- **Interactive Benchmark Sheets:** <https://hanzo.ai/benchmarks>
- **Vertical Agentic Cloud Whitepaper (18 pp. PDF):** <https://papers.hanzo.ai/pdfs/hanzo-vertical-agentic-cloud.pdf>

## Real-World Systems & Cross-Node Benchmarks (`2026-12-19 UTC`)

1. **[Hanzo Vertical Agentic Cloud vs. 11-Container DIY OSS Stack](cloud/vertical-stack-vs-oss/README.md)** ([interactive sheet](https://hanzo.ai/benchmarks/vertical-cloud-vs-oss)) — Single bare-metal server (`56 vCPU / 62 GiB`) cross-host switched LAN head-to-head exercising all 8 cloud layers (`6,920` verified turns · `442,880` SSE chunks · `907 MB` S3 bytes · `0` errors) comparing **Hanzo Vertical ZAP Cloud (8 pods)** against a **11-Container DIY OSS Stack** (LiteLLM Python/JSON + Keycloak + Vault + OpenFGA gRPC + Envoy + MinIO + PostgreSQL 17 + NATS + Valkey + ClickHouse + OTel): **`6.50×` lower idle RAM** (`818 MiB` vs `5,313 MiB`), **`5.00×` higher TPS/GiB** (`27.47` vs `5.49`), **`2.43×` TPS & `10.91×` lower p99 at `C=8`**, **`3.28×–5.39×` faster AI streaming**, LiteLLM `12×` OOMKill at `2 GiB`, **`4/4` vs `0/4` security red-team pass**. Includes the **20-turn control-plane tax** (`4.31×–5.83×` faster, `17.6×–19.0×` less heap) and **live 3-node HA cluster density** (`4.63 GiB` Tier A / `31.19 GiB` full HA cloud).
2. **[Hanzo ZAP-Native Control & AI Streaming (`v1.9.9` Pure-PQ mTLS 1.3) vs. gRPC Service Mesh & HTTP/1.1 JSON/SSE](transport/zap-v199-crossnode/README.md)** ([interactive sheet](https://hanzo.ai/benchmarks/zap-pure-pq-transport)) — Real physical switched LAN (ARM64 → x86_64, `5` trials ± `95% CI`, `ML-KEM-1024 + ML-DSA-65`, `6/6` PQ gate): **`2.43M tok/s`** at `C=256` (**`3.56×` vs gRPC · `6.01×` vs SSE · `6.14×` faster TTFT · `114×` less server heap · `0 µs` GC**), **`79,850 RPS`** unary `64 B C=128` (**`9.16×` lower p99.9** vs gRPC), and **`39,298` achieved RPS** (`0` drops) on `40k RPS` open-loop Poisson load with **`107×` lower GC pause** than gRPC.
3. **[AI Gateways Head-to-Head & `zap-proto.io/go v1.9.10` Pooled Pure-PQ](gateways/README.md)** — Cross-node switched LAN (`ARM64` → `x86_64`, `4 vCPU / 4 GiB`, `5` trials ± Student-t `95% CI`): pre-fix `v1.9.9` vs post-fix `v1.9.10` (`797k` tok/s `C=64` Full Stack, `13.78×`; `936k` tok/s `C=256` Egress), paced Workload 1 and unpaced Workload 2 (`1.51M` tok/s Egress, `0` errors) vs Envoy `v1.33` + `ext_proc`, Paradigm Centaur `iron-proxy`, Bifrost `v2.9.2`, Portkey `v1.15.2`, and LiteLLM `v1.114.2` (`OOMKilled` at `C=256`). Includes portable Go harness and `run-all.sh`.
4. **[Hanzo Full Stack vs. Paradigm Centaur Full Stack (`v2026.12.18`)](cloud/fullstack-vs-centaur/README.md)** — Sanitized dataset comparing `hanzo-zen` + `hanzo-egress` Pure-PQ mTLS 1.3 vs Centaur's 4 live in-cluster services (`pgvector` + `proxy-sync` + `token-broker` + `iron-proxy`) under `4 vCPU / 4 GiB`, documenting the `sandboxes.agents.x-k8s.io` CRD boundary.
5. **[Cross-Host Data Plane: Hanzo S3 vs. MinIO & Hanzo PubSub vs. NATS](dataplane/s3-pubsub/README.md)** — Switched LAN (`1 Gbps`, `ARM64` → `x86_64`, `4`–`5` trials ± Student-t `95% CI`): object store `4 KiB`–`4 MiB` GET/PUT (`1.75×` `4 KiB GET C=64`, `11.76×` `4 MiB PUT C=64` with `0` vs `192` errors) and durable JetStream Pub+Ack (`1.08×` `256 B C=1`, `1.43×` `4 KiB C=16`, honest `0.51×`/`0.61×` gap at `256 B C=16/64`).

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
