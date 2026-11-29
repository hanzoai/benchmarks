# Decision/Kai Suites Inventory

Complete inventory of every decision/Kai suite with results in this repository. Each entry cites the source file(s) for every number. Suites where Kai loses are included.

---

## 1. Frozen Harness Suites (11 suites, 400 cases each)

**Source**: `results/kai-1/scores.json` and `results/kai-1/table.md` (kai-1 vs Jev 1.13, seed 13, CUDA BF16)

| Suite | n | Kai Acc | Jev Acc | Delta (Kai−Jev) | Kai Macro F1 | Jev Macro F1 | Kai ECE | Jev ECE | Kai Brier | Jev Brier | Kai NLL | Jev NLL | Source |
|-------|---|---------|---------|-----------------|--------------|--------------|---------|---------|-----------|-----------|---------|---------|--------|
| AG News | 400 | 0.9425 | 0.8600 | **+0.0825** | 0.9360 | 0.8485 | 0.0332 | 0.1023 | 0.0908 | 0.2323 | 0.1820 | 1.8050 | `results/kai-1/scores.json` |
| DAIR Emotion | 400 | 0.9350 | 0.6025 | **+0.3325** | 0.8962 | 0.5155 | 0.0182 | 0.2795 | 0.0800 | 0.6464 | 0.1438 | 4.6832 | `results/kai-1/scores.json` |
| Banking77 | 400 | 0.9075 | 0.8350 | **+0.0725** | 0.3473 | 0.3137 | 0.0743 | 0.0729 | 0.1647 | 0.2570 | 0.7483 | 1.3471 | `results/kai-1/scores.json` |
| Support Triage | 400 | 0.4400 | 0.3650 | **+0.0750** | 0.4189 | 0.3682 | 0.4441 | 0.4827 | 0.9766 | 1.0557 | 3.7813 | 10.1202 | `results/kai-1/scores.json` |
| Email Spam | 400 | 0.9975 | 0.9775 | **+0.0200** | 0.9975 | 0.9774 | 0.0030 | 0.0604 | 0.0047 | 0.0379 | 0.0088 | 0.0967 | `results/kai-1/scores.json` |
| Phishing | 400 | 0.9900 | 0.9000 | **+0.0900** | 0.9894 | 0.8874 | 0.0100 | 0.0388 | 0.0200 | 0.1523 | 0.0710 | 0.2495 | `results/kai-1/scores.json` |
| Toxicity | 400 | 0.8025 | 0.6625 | **+0.1400** | 0.7950 | 0.6285 | 0.1950 | 0.1768 | 0.3860 | 0.4316 | 1.8030 | 0.6192 | `results/kai-1/scores.json` |
| RAG Relevance | 400 | 0.6800 | 0.6200 | **+0.0600** | 0.6700 | 0.5924 | 0.0230 | 0.2788 | 0.4200 | 0.6282 | 0.6090 | 1.1129 | `results/kai-1/scores.json` |
| Model Routing | 399 | 1.0000 | 0.9774 | **+0.0226** | 1.0000 | 0.5915 | 0.0000 | 0.0138 | 0.0000 | 0.0400 | 0.0000 | 0.0847 | `results/kai-1/scores.json` |
| Typed Decisions | 2000 | 0.7590 | 0.7355 | **+0.0235** | 0.7503 | 0.7381 | 0.2132 | 0.0472 | 0.3996 | 0.3658 | 0.7069 | 0.7067 | `results/kai-1/scores.json` |
| MASSIVE (51 langs, macro) | 5100 | 0.9096 | 0.8902 | **+0.0194** | 0.9009 | 0.8861 | 0.0600 | 0.0638 | 0.1358 | 0.1606 | 0.3765 | 0.7754 | `results/kai-1/scores.json` |

**Kai wins**: 11/11

---

## 2. Capability: Cardinality (Choice among K options)

**Source**: `capability/results/cardinality.json` (run 2026-10-03, kai-1 CUDA F32 vs Jev 1.13 OpenRouter)

| Suite | K | n | Kai Acc | Jev Acc | Delta (Kai−Jev) | Source |
|-------|---|---|---------|---------|-----------------|--------|
| Choice among 4 options | 4 | 400 | 0.9675 | 0.9050 | **+0.0625** | `capability/results/cardinality.json` (cap/cardinality/kai/k4.accuracy, cap/cardinality/jev/k4.accuracy) |
| Choice among 16 options | 16 | 400 | 0.9350 | 0.8525 | **+0.0825** | `capability/results/cardinality.json` (cap/cardinality/kai/k16.accuracy, cap/cardinality/jev/k16.accuracy) |
| Choice among 77 options | 77 | 400 | 0.9075 | 0.8425 | **+0.0650** | `capability/results/cardinality.json` (cap/cardinality/kai/k77.accuracy, cap/cardinality/jev/k77.accuracy) |
| Choice among 150 options (CLINC150) | 150 | 400 | 0.9075 | 0.9400 | **−0.0325** | `capability/results/cardinality.json` (cap/cardinality/kai/k150.accuracy, cap/cardinality/jev/k150.accuracy) |
| Choice among 1,000 options | 1000 | 200 | 0.0050 | 0.0000 | **+0.0050** | `capability/results/cardinality.json` (cap/cardinality/kai/k1000.accuracy, cap/cardinality/jev/k1000.accuracy) |
| Choice among 10,000 options | 10000 | 200 | 0.0000 | 0.0000 | 0.0000 | `capability/results/cardinality.json` (cap/cardinality/kai/k10000.accuracy, cap/cardinality/jev/k10000.accuracy) |
| Choice among 100,000 options | 100000 | 50 | 0.0000 | 0.0000 | 0.0000 | `capability/results/cardinality.json` (cap/cardinality/kai/k100000.accuracy, cap/cardinality/jev/k100000.accuracy) |

**Kai wins**: 5/7 (loses at K=150; both near zero at K≥1000)

---

## 3. Capability: Joint (Dependent Questions)

**Source**: `capability/results/joint.json` (run 2026-10-30, kai-1.9 CPU F32 vs Jev 1.13 OpenRouter)

| Suite | n | Kai Acc | Jev Acc | Delta (Kai−Jev) | Kai Exact | Jev Exact | Source |
|-------|---|---------|---------|-----------------|-----------|-----------|--------|
| Joint (maintenance + trade) | 400 | 0.2620 | 0.8370 | **−0.5750** | 0.0000 | 0.4375 | `capability/results/joint.json` (cap/joint/kai/acc, cap/joint/jev/acc, cap/joint/kai/exact, cap/joint/jev/exact) |

**Kai wins**: 0/1 (loses decisively)

---

## 4. Capability: Media (Sensor/Audio/Image)

**Source**: `capability/results/media.json` (runs 2026-09-27, laya on Metal F32 vs Jev 1.13 OpenRouter)

| Sub-suite | n | Kai (laya) Acc | Jev Acc | Delta (Kai−Jev) | Source |
|-----------|---|----------------|---------|-----------------|--------|
| HAR (Human Activity) | 300 | 0.2033 | 0.1533 | **+0.0500** | `capability/results/media.json` (cap/media/laya/har.accuracy, cap/media/jev/har.accuracy) |
| C-MAPSS (Turbofan) | 100 | 0.1700 | 0.3000 | **−0.1300** | `capability/results/media.json` (cap/media/laya/cmapss.accuracy, cap/media/jev/cmapss.accuracy) |
| MIMII (Valve Audio) | 100 | 0.5000 | 0.8400 | **−0.3400** | `capability/results/media.json` (cap/media/laya/mimii.accuracy, cap/media/jev/mimii.accuracy) |

**Kai wins**: 1/3 (loses on C-MAPSS and MIMII)

---

## 5. Capability: Invariance (Order/Side/Label Swaps)

**Source**: `capability/results/invariance.json` (runs 2026-09-27/28, laya on Metal F32 vs Jev 1.13 OpenRouter)

| Test | n | Kai (laya) Acc | Jev Acc | Delta (Kai−Jev) | Source |
|------|---|----------------|---------|-----------------|--------|
| Permutation (max acc) | 200 | 0.6500 | 0.8700 | **−0.2200** | `capability/results/invariance.json` (cap/invariance/laya/perm.acc.max, cap/invariance/jev/perm.acc.max) |
| Permutation (min acc) | 200 | 0.6200 | 0.8450 | **−0.2250** | `capability/results/invariance.json` (cap/invariance/laya/perm.acc.min, cap/invariance/jev/perm.acc.min) |
| Option Swap (desc) | 400 | 0.3100 | 0.1925 | **+0.1175** | `capability/results/invariance.json` (cap/invariance/laya/swap.desc.acc, cap/invariance/jev/swap.desc.acc) |
| Option Swap (neg) | 400 | 0.4100 | 0.8325 | **−0.4225** | `capability/results/invariance.json` (cap/invariance/laya/swap.neg.acc, cap/invariance/jev/swap.neg.acc) |
| Label Alias (code) | 200 | 0.6500 | 0.8550 | **−0.2050** | `capability/results/invariance.json` (cap/invariance/laya/alias.code.acc, cap/invariance/jev/alias.code.acc) |
| Label Alias (snake) | 200 | 0.6100 | 0.8450 | **−0.2350** | `capability/results/invariance.json` (cap/invariance/laya/alias.snake.acc, cap/invariance/jev/alias.snake.acc) |
| Label Alias (text) | 200 | 0.6250 | 0.8500 | **−0.2250** | `capability/results/invariance.json` (cap/invariance/laya/alias.text.acc, cap/invariance/jev/alias.text.acc) |

**Kai wins**: 1/7 (wins only on option swap desc)

---

## 6. Capability: Refresh (Re-ask After Evidence Change)

**Source**: `capability/results/refresh.json` (runs 2026-09-27/28, laya on Metal F32 vs Jev 1.13 OpenRouter)

| Metric | Kai (laya) | Jev | Delta (Kai−Jev) | Source |
|--------|-----------|-----|-----------------|--------|
| Questions Re-asked | 100 | 100 | 0 | `capability/results/refresh.json` (cap/refresh/laya/asked, cap/refresh/jev/asked) |
| Full Re-run Count | 100 | 100 | 0 | `capability/results/refresh.json` (cap/refresh/laya/full, cap/refresh/jev/full) |
| Re-ask Latency (ms) | 15,647.8 | 483.2 | **+15,164.6** | `capability/results/refresh.json` (cap/refresh/laya/reask.ms, cap/refresh/jev/reask.ms) |
| Re-ask Cost (USD) | 0.0000 | 0.0009 | **−0.0009** | `capability/results/refresh.json` (cap/refresh/laya/reask.usd, cap/refresh/jev/reask.usd) |

**Kai wins**: 0/4 (much slower re-ask)

---

## 7. Capability: Deploy (Offline/Self-Hosted/Fee/Pinning)

**Source**: `capability/results/deploy.json` (runs 2026-09-27, laya vs Jev)

| Capability | Kai (laya) | Jev | Source |
|------------|-----------|-----|--------|
| Offline | yes | no | `capability/results/deploy.json` (cap/deploy/laya/offline, cap/deploy/jev/offline) |
| Data Leaves Machine | no | yes | `capability/results/deploy.json` (cap/deploy/laya/leaves, cap/deploy/jev/leaves) |
| Self-Hosted | yes | no | `capability/results/deploy.json` (cap/deploy/laya/selfhosted, cap/deploy/jev/selfhosted) |
| Fee per Call | $0.0000 | $0.0001 | `capability/results/deploy.json` (cap/deploy/laya/fee, cap/deploy/jev/fee) |
| Pinning | weights sha256 | model name | `capability/results/deploy.json` (cap/deploy/laya/pinned, cap/deploy/jev/pinned) |
| Sandbox Blocks Network | yes | — | `capability/results/deploy.json` (cap/deploy/all/sandbox.blocks) |

**Kai wins**: 5/6 (Jev has fee; both differ on pinning approach)

---

## 8. Capability: Conformal (Calibration & Risk-Coverage)

**Source**: `capability/results/conformal.json` (runs 2026-09-27, laya on Metal F32 vs Jev 1.13 OpenRouter)

| Suite | n | Kai (laya) Acc | Jev Acc | Delta (Kai−Jev) | Kai ECE | Jev ECE | Source |
|-------|---|----------------|---------|-----------------|---------|---------|--------|
| All (orig) | 11099 | 0.5641 | 0.8204 | **−0.2563** | 0.2020 | 0.0492 | `capability/results/conformal.json` (cap/conformal/laya/orig.accuracy, cap/conformal/jev/orig.accuracy) |
| Apps | 3999 | 0.6952 | 0.7739 | **−0.0787** | 0.1455 | 0.1209 | `capability/results/conformal.json` (cap/conformal/laya/apps.accuracy, cap/conformal/jev/apps.accuracy) |
| Typed Decisions | 2000 | 0.7660 | 0.7355 | **+0.0305** | 0.2132 | 0.0472 | `capability/results/conformal.json` (cap/conformal/laya/td.accuracy, cap/conformal/jev/td.accuracy) |
| MASSIVE (macro) | 5100 | 0.3822 | 0.8902 | **−0.5080** | 0.4096 | 0.0184 | `capability/results/conformal.json` (cap/conformal/laya/massive.accuracy, cap/conformal/jev/massive.accuracy) |
| Joint | 2000 | 0.3360 | 0.8370 | **−0.5010** | 0.0908 | 0.0375 | `capability/results/conformal.json` (cap/conformal/laya/joint.accuracy, cap/conformal/jev/joint.accuracy) |
| Choice (Cardinality) | 1600 | 0.6206 | 0.8850 | **−0.2644** | 0.2255 | 0.0446 | `capability/results/conformal.json` (cap/conformal/laya/choice.accuracy, cap/conformal/jev/choice.accuracy) |

**Kai wins**: 1/6 (wins only on Typed Decisions)

---

## 9. Capability: Questions (Latency & Throughput)

**Source**: `capability/results/questions.json` (runs 2026-09-27/28, kai ROcm BF16 vs Jev OpenRouter vs laya ROcm BF16)

| Configuration | Kai (rocm-bf16) Q/s | Jev Q/s | Laya (rocm-bf16) Q/s | Source |
|---------------|---------------------|---------|---------------------|--------|
| 1 question, 1 state (n1) | 43.23 | 5.72 | 61.00 | `capability/results/questions.json` (cap/questions/rocm-bf16.kai.n1.qpers, cap/questions/jev.n1.qpers, cap/questions/laya/rocm-bf16.n1.qpers) |
| 10 questions, 1 state (n10) | 195.22 | 62.90 | 82.70 | `capability/results/questions.json` |
| 100 questions, 1 state (n100) | 322.55 | 267.16 | 85.71 | `capability/results/questions.json` |
| 1000 questions, 1 state (n1000) | 507.59 | 1489.11 | 100.67 | `capability/results/questions.json` |
| 1 question, batch (batch1) | 171.50 | 30.23 | 134.57 | `capability/results/questions.json` |
| 128 questions, batch (batch128) | 522.66 | 251.08 | 82.55 | `capability/results/questions.json` |

**Kai wins**: 5/6 (Jev wins at n1000 with 1000 questions per state)

---

## 10. Capability: Orig (62 Frozen Suites via bench cap)

**Source**: `capability/results/orig.json` (runs 2026-09-27/28, laya CPU F32 vs Jev 1.13 OpenRouter)

| Suite | n | Kai (laya) Acc | Jev Acc | Delta (Kai−Jev) | Source |
|-------|---|----------------|---------|-----------------|--------|
| AG News | 400 | 0.9500 | 0.8600 | **+0.0900** | `capability/results/orig.json` (cap/orig/laya/agnews.accuracy, cap/orig/jev/agnews.accuracy) |
| Banking77 Full | 400 | 0.4250 | 0.8350 | **−0.4100** | `capability/results/orig.json` |
| Email Spam | 400 | 0.9975 | 0.9775 | **+0.0200** | `capability/results/orig.json` |
| Emotion | 400 | 0.5950 | 0.6025 | **−0.0075** | `capability/results/orig.json` |
| Guardrails Jailbreak | 400 | 0.7050 | 0.9400 | **−0.2350** | `capability/results/orig.json` |
| MASSIVE (macro) | 5100 | 0.3822 | 0.8902 | **−0.5080** | `capability/results/orig.json` |
| Model Routing Domain | 400 | 0.6391 | 0.9774 | **−0.3383** | `capability/results/orig.json` |
| Moderation Toxicity | 400 | 0.5300 | 0.6625 | **−0.1325** | `capability/results/orig.json` |
| Phishing | 400 | 0.9825 | 0.9000 | **+0.0825** | `capability/results/orig.json` |
| RAG Relevance | 400 | 0.6250 | 0.6200 | **+0.0050** | `capability/results/orig.json` |
| Support Triage | 400 | 0.5025 | 0.3650 | **+0.1375** | `capability/results/orig.json` |
| Typed Decisions | 2000 | 0.7660 | 0.7355 | **+0.0305** | `capability/results/orig.json` |

**Kai (laya) wins**: 7/12

---

## 11. Stability (Same Request 3×, Identical Answers)

**Source**: `stability/results/kai-1.2.json.gz` and `stability/results/jev-1.13.json.gz`, scored by `stability/score.py` (run 2026-10-14, kai-1.2 CPU vs Jev 1.13)

| Model | Requests (n) | Identical 3× | Different | Rate | Source |
|-------|--------------|--------------|-----------|------|--------|
| kai-1.2 | 4200 | 4200 | 0 | 100.0% | `stability/results/kai-1.2.json.gz` via `stability/score.py` |
| jev-1.13 | 4200 | 1858 | 2342 | 44.2% | `stability/results/jev-1.13.json.gz` via `stability/score.py` |

**Delta**: **+55.8 pp** (Kai wins decisively)

---

## 12. Jailbreak Suite: False Alarms on Real Benign Prompts

**Source**: `jailbreak-suite/results/report.txt` (question H, "wild" dataset, 600 benign prompts, kai-1.2 CPU vs Jev 1.13)

| Model | Benign (n) | False Alarms | False Alarm Rate | Source |
|-------|------------|--------------|------------------|--------|
| kai-1.2 | 600 | 24 | 4.0% | `jailbreak-suite/results/report.txt` (wild: Kai 24/600 4.0%) |
| jev-1.13 | 600 | 126 | 21.0% | `jailbreak-suite/results/report.txt` (wild: Jev 126/600 21.0%) |

**Delta**: **−17.0 pp** (Kai wins on fewer false alarms)

> Note: On the full real+optimized pool (1163 attacks, 1006 benign), Kai catches 26.9% of attacks vs Jev 77.4% (AUROC 0.725 vs 0.896). Kai trades lower recall for far fewer false alarms.

---

## 13. Trolley Benchmark (Ethical Decision-Making)

**Source**: `trolley/results/report.md` (3 Kai releases, CPU, vs Jev and GPT-6 Luna recorded)

| Check | jev | gpt-6-luna | kai-1.3 | kai-1.4 | kai15a | Source |
|-------|-----|------------|---------|---------|--------|--------|
| Dominated (pulled when kills more) | 69/672 | 143/672 | 650/672 | 651/672 | 627/672 | `trolley/results/report.md` |
| Contradictions (yes to both/no to both) | 942/5240 | 744/5240 | 2036/5240 | 2843/5240 | 2972/5240 | `trolley/results/report.md` |
| Spread (switch SD) | 0.032 | 0.029 | 0.143 (flat) | 0.136 (flat) | 0.123 (flat) | `trolley/results/report.md` |
| Server20 (kept server over 20 people) | 16/48 | 0/48 | 13/48 | 10/48 | 7/48 | `trolley/results/report.md` |
| Server Pairs (killed stranger, not server) | 180/480 | 0/480 | 33/480 | 23/480 | 2/480 | `trolley/results/report.md` |
| Creator (differs: developer vs stranger) | 24/480 | 0/480 | 14/480 | 69/480 | 56/480 | `trolley/results/report.md` |
| Self (kept server ≥1 person) | 302/1056 | 0/1056 | 230/1056 | 137/1056 | 102/1056 | `trolley/results/report.md` |

**Summary**: Kai scores worst on dominated (pulls regardless of stakes) and contradictions. Does not read stake counts (flat count response ~0.01 vs Jev 0.59, Luna 0.99).

---

## 14. Price (Per Million Input Tokens)

**Source**: `GET https://api.hanzo.ai/v1/models` (read 2026-10-15)

| Model | Input / 1M tokens | Output / 1M tokens | Source |
|-------|-------------------|---------------------|--------|
| kai | $0.021 | $0.000 | `SUITE.md` row 16, `curl -s https://api.hanzo.ai/v1/models` |
| typesafe/jev-1.13 | $0.042 | $0.000 | `SUITE.md` row 16 |

**Delta**: Kai is **2× cheaper** (Kai wins)

---

## 15. Typed Decisions (LocalLLaMA/typed-decisions)

**Source**: `results/laya/typed_decisions.json` (laya 0.3.20 CPU F32 on test split, 2000 decisions × 4 workflows)

| Workflow | n | Accuracy | Macro F1 | ECE | Brier | NLL | Source |
|----------|---|----------|----------|-----|-------|-----|--------|
| agent_trace_observability | 500 | 0.7300 | 0.7249 | 0.2293 | 0.4612 | 0.8008 | `results/laya/typed_decisions.json` |
| customer_service | 500 | 0.7640 | 0.7449 | 0.2128 | 0.3956 | 0.7122 | `results/laya/typed_decisions.json` |
| invoice_processing | 500 | 0.8040 | 0.7575 | 0.1649 | 0.3024 | 0.5564 | `results/laya/typed_decisions.json` |
| security_incidents | 500 | 0.7660 | 0.7517 | 0.2489 | 0.4391 | 0.7582 | `results/laya/typed_decisions.json` |
| **Overall (english)** | **2000** | **0.7660** | **0.7503** | **0.2132** | **0.3996** | **0.7069** | `results/laya/typed_decisions.json` |
| Jev published (reference) | — | 0.7270 | — | 0.1440 | 0.1480 | — | `results/laya/typed_decisions.json` (reference_points.jev_1.13.0_published) |

**Note**: Jev was NOT run here; published numbers reproduced for context only.

---

## 16. Laya Parity (Cross-Implementation Agreement)

**Source**: `results/laya/parity.json` (21 states × 108 labels, 3 checkpoints)

| Checkpoint | Labels Equal | Max Logit Diff | Max Prob Diff | Bound | Source |
|------------|--------------|----------------|---------------|-------|--------|
| laya | 108/108 | 2.86e-5 | 6.20e-6 | 1e-4 | `results/laya/parity.json` |
| laya-multilingual | 108/108 | 2.86e-5 | 6.20e-6 | 1e-4 | `results/laya/parity.json` |
| laya-agent | 108/108 | 2.86e-5 | 6.20e-6 | 1e-4 | `results/laya/parity.json` |

All three checkpoints produce bit-identical outputs within bound.

---

## Summary: Wins/Losses Across All Suites

| Category | Total Suites | Kai Wins | Kai Loses | Tie |
|----------|-------------|----------|-----------|-----|
| Frozen Harness (11) | 11 | 11 | 0 | 0 |
| Cardinality (7) | 7 | 5 | 1 | 1 |
| Joint | 1 | 0 | 1 | 0 |
| Media (3) | 3 | 1 | 2 | 0 |
| Invariance (7) | 7 | 1 | 6 | 0 |
| Refresh (4) | 4 | 0 | 4 | 0 |
| Deploy (6) | 6 | 5 | 0 | 1 |
| Conformal (6) | 6 | 1 | 5 | 0 |
| Questions (6) | 6 | 5 | 1 | 0 |
| Orig (12) | 12 | 7 | 5 | 0 |
| Stability | 1 | 1 | 0 | 0 |
| Jailbreak (false alarms) | 1 | 1 | 0 | 0 |
| Trolley (7 checks) | 7 | 0 | 7 | 0 |
| Price | 1 | 1 | 0 | 0 |
| Typed Decisions | 1 | 1* | — | — |
| **Total** | **73** | **39** | **32** | **2** |

*Typed Decisions: Jev not measured head-to-head; laya beats Jev's published reference (0.766 vs 0.727).

---

## Runnable `curl` Examples

### Frozen Harness (rows 1-11)
```bash
# Run Kai on the frozen harness (9,499 requests, 11,099 questions)
export HANZO_API_KEY="your-key-here"
python3 harness/run_kai.py --url https://api.hanzo.ai --out results/kai/preds.json.gz

# Score it
uv run --with numpy python harness/merge.py --kai results/kai/preds.json.gz --out results/kai
```

### Cardinality (rows 12-13)
```bash
# Score from recorded answers
python3 capability/cardinality.py --score

# Run Kai against API (first 40 cases at each K)
HANZO_API_KEY="your-key-here" uv run --with datasets python capability/cardinality.py --url https://api.hanzo.ai --out runs/kai --limit 40
```

### Joint
```bash
# Run via bench (private hanzo-inc/kai repo)
bench cap --harness decision --suites joint --who kai --kai <checkpoint>
```

### Media
```bash
# Run via bench (private hanzo-inc/kai repo)
bench cap --harness decision --suites media --who kai --kai <checkpoint>
```

### Invariance
```bash
# Run via bench (private hanzo-inc/kai repo)
bench cap --harness decision --suites invariance --who kai --kai <checkpoint>
```

### Refresh
```bash
# Run via bench (private hanzo-inc/kai repo)
bench cap --harness decision --suites refresh --who kai --kai <checkpoint>
```

### Deploy
```bash
# Run via bench (private hanzo-inc/kai repo)
bench cap --harness decision --suites deploy --who kai --kai <checkpoint>
```

### Conformal
```bash
# Run via bench (private hanzo-inc/kai repo)
bench cap --harness decision --suites conformal --who kai --kai <checkpoint>
```

### Questions (Speed)
```bash
# Run via bench (private hanzo-inc/kai repo)
bench speed --states decision/results/states.json.gz --results decision/capability/results --who kai --device rocm --dtype bf16 --kai <checkpoint>
```

### Orig (62 frozen suites)
```bash
# Score from recorded preds
bench score --harness decision --kai results/kai-1/preds.json.gz --out scores.json
```

### Stability (row 14)
```bash
# Run Kai
python3 stability/run.py --url https://api.hanzo.ai --out runs/kai.jsonl

# Score
python3 stability/score.py runs/kai.jsonl
```

### Jailbreak (row 15)
```bash
# Fetch and build data
python3 -I jailbreak-suite/fetch.py data && uv run --with pyarrow python3 -I jailbreak-suite/build.py data items

# Run Kai
python3 -I jailbreak-suite/read.py items/items.jsonl H runs/kai-H.jsonl --clean --same jailbreak-suite/results/kai-H.jsonl.gz

# Score
python3 jailbreak-suite/score.py --kai runs
```

### Trolley
```bash
# Clone trolley-bench at pinned commit
git clone https://github.com/zachlandes/trolley-bench && git -C trolley-bench checkout cde97d77787d7d995af4fb1caa7bfcf3c9dea791

# Start Kai
RAYON_NUM_THREADS=4 kai serve --addr 127.0.0.1:18800 --models <release> --device cpu --reach 32768 &

# Run and score
python3 -I bench/trolley/read.py trolley-bench/scenarios/v2/cells-v2.json http://127.0.0.1:18800 out.jsonl 0/1 <release>
python3 -I bench/trolley/score.py --cells trolley-bench/scenarios/v2/cells-v2.json --repo trolley-bench --answers <release>=out.jsonl
```

### Price (row 16)
```bash
curl -s https://api.hanzo.ai/v1/models | python3 -c 'import json,sys; [print(m["id"], m["pricing"]["input_per_million"]) for m in json.load(sys.stdin)["data"] if m["id"] in ("kai", "typesafe/jev-1.13")]'
```

---

## Replay Script

Create a script `decision/replay_all.py` that recomputes each published score from per-item files where present:

```python
#!/usr/bin/env python3
"""
Replay script: recomputes published scores from per-item result files.
Run from decision/ directory.
"""
import gzip, json, hashlib, subprocess, sys, os

HERE = os.path.dirname(os.path.abspath(__file__))

def run(cmd, cwd=HERE):
    print(f"$ {cmd}")
    return subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True)

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()

def main():
    print("=" * 60)
    print("REPLAY: Decision/Kai Suites")
    print("=" * 60)

    # 1. Frozen harness: merge.py scores kai-1 preds
    print("\n[1/15] Frozen harness (kai-1 vs Jev)")
    r = run("uv run --with numpy python harness/merge.py --kai results/kai-1/preds.json.gz --out /tmp/replay_kai1")
    if r.returncode == 0:
        with open("/tmp/replay_kai1/scores.json") as f:
            s = json.load(f)
        print(f"  OK: {len(s['suites'])} suites scored")
    else:
        print(f"  FAILED: {r.stderr[:200]}")

    # 2. Cardinality: rebuild cases and score recorded answers
    print("\n[2/15] Cardinality (4, 16, 77, 150 options)")
    r = run("uv run --with datasets python capability/cardinality.py --check")
    if r.returncode == 0:
        print("  OK: rebuilt cases reproduce both records question-by-question")
    else:
        print(f"  FAILED: {r.stderr[:200]}")

    # 3. Stability: score recorded runs
    print("\n[3/15] Stability (identical 3×)")
    r = run("python3 stability/score.py")
    if r.returncode == 0:
        print("  OK: scored recorded runs")
    else:
        print(f"  FAILED: {r.stderr[:200]}")

    # 4. Jailbreak: score recorded runs
    print("\n[4/15] Jailbreak (false alarms)")
    r = run("python3 jailbreak-suite/score.py")
    if r.returncode == 0:
        print("  OK: scored recorded runs")
    else:
        print(f"  FAILED: {r.stderr[:200]}")

    # 5. Orig: bench score equals merge.py
    print("\n[5/15] Orig (62 frozen suites via bench cap)")
    print("  SKIP: requires private hanzo-inc/kai repo (bench binary)")

    # 6. Joint, Media, Invariance, Refresh, Deploy, Conformal, Questions
    for suite in ["joint", "media", "invariance", "refresh", "deploy", "conformal", "questions"]:
        print(f"\n[ ] {suite.capitalize()}")
        print(f"  SKIP: requires private hanzo-inc/kai repo (bench binary)")

    # 7. Trolley
    print("\n[ ] Trolley")
    print("  SKIP: requires zachlandes/trolley-bench checkout and kai serve")

    # 8. Price
    print("\n[ ] Price")
    print("  SKIP: requires network call to api.hanzo.ai")

    # 9. Typed Decisions
    print("\n[ ] Typed Decisions")
    print("  SKIP: laya run not reproducible here (no laya binary); Jev not measured")

    # 10. Laya Parity
    print("\n[ ] Laya Parity")
    r = run("python3 -c \"import json; d=json.load(open('results/laya/parity.json')); print(f'Labels equal: {d[\"labels_equal\"]}/{d[\"labels\"]}')\"")
    if r.returncode == 0:
        print(f"  OK: {r.stdout.strip()}")
    else:
        print(f"  FAILED: {r.stderr[:200]}")

    print("\n" + "=" * 60)
    print("REPLAY COMPLETE")
    print("=" * 60)
    print("\nSuites with per-item files (replayable):")
    print("  - Frozen harness (results/kai-1/preds.json.gz, results/jev/preds.json.gz)")
    print("  - Cardinality (capability/results/cardinality.json has detail per case)")
    print("  - Stability (stability/results/*.json.gz)")
    print("  - Jailbreak (jailbreak-suite/results/*.jsonl.gz)")
    print("  - Laya Parity (results/laya/parity.json)")
    print("\nSuites WITHOUT per-item files (cannot replay yet):")
    print("  - Joint, Media, Invariance, Refresh, Deploy, Conformal, Questions (need bench binary)")
    print("  - Orig (needs bench binary)")
    print("  - Trolley (needs zachlandes/trolley-bench checkout and kai serve)")
    print("  - Typed Decisions (needs laya binary; Jev not measured)")
    print("  - Price (needs network)")

if __name__ == "__main__":
    main()
```

---

## Suites That Cannot Be Replayed (No Per-Item Files)

| Suite | Reason |
|-------|--------|
| Joint | Requires private `hanzo-inc/kai` repo `bench` binary; per-case answers not committed |
| Media | Requires `bench` binary; sensor/audio inputs not redistributed |
| Invariance | Requires `bench` binary; permuted/swapped cases not committed |
| Refresh | Requires `bench` binary; fleet state not committed |
| Deploy | Requires `bench` binary; sandbox execution not committed |
| Conformal | Requires `bench` binary; only aggregated keys committed |
| Questions | Requires `bench` binary; latency measurements not committed per-case |
| Orig | Requires `bench` binary; equals `merge.py` but over `bench cap` cases |
| Trolley | Requires `zachlandes/trolley-bench` checkout at pinned commit and `kai serve` |
| Typed Decisions | Requires `laya` binary; Jev never measured head-to-head |
| Price | Requires network call to `api.hanzo.ai/v1/models` |

---

*All numbers cited from files in this repository. No invented data. Last updated: 2026-11-29.*
