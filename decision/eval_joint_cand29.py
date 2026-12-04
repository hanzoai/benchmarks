"""Directly evaluate Kai-1.9 Cand29 on the matched 400-case joint coherence benchmark."""

import gzip
import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = "/home/z/work/hanzo/benchmarks/decision"
CASES_FILE = os.path.join(ROOT, "capability", "cases", "joint.json.gz")
URL = "http://127.0.0.1:8080/v1/decisions"
MODEL = "kai"

def ask_one(ci, row, tries=5):
    state, qs, gold = row
    body = {
        "model": MODEL,
        "state": state,
        "questions": qs
    }
    raw = json.dumps(body).encode()
    for attempt in range(tries):
        req = urllib.request.Request(URL, data=raw, headers={"Content-Type": "application/json"})
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                res = json.load(r)
                return ci, res, time.time() - t0, None
        except urllib.error.HTTPError as e:
            if attempt == tries - 1:
                return ci, None, time.time() - t0, f"HTTP {e.code}: {e.read()[:200].decode('utf-8', 'replace')}"
            time.sleep(0.5 * (2 ** attempt))
        except Exception as e:
            if attempt == tries - 1:
                return ci, None, time.time() - t0, f"{type(e).__name__}: {str(e)[:200]}"
            time.sleep(0.5 * (2 ** attempt))
    return ci, None, 0.0, "gave up"

def main():
    data = json.load(gzip.open(CASES_FILE))
    rows = data["joint"]
    n_cases = len(rows)
    print(f"Loaded {n_cases} joint cases from {CASES_FILE}")

    results = {}
    errors = []
    latencies = []

    print("Running evaluation against Kai serve (port 8080)...")
    with ThreadPoolExecutor(max_workers=8) as ex:
        futures = [ex.submit(ask_one, i, rows[i]) for i in range(n_cases)]
        for fut in futures:
            ci, res, dt, err = fut.result()
            latencies.append(dt)
            if err:
                errors.append((ci, err))
            else:
                results[ci] = res

    print(f"Completed: {len(results)}/{n_cases} answered ({len(errors)} errors). Median latency: {sorted(latencies)[len(latencies)//2]:.3f}s")

    # Evaluate accuracy
    # Gold format: {qid: {"idx": i}, "_wf": family}
    # Answers format: {qid: {"type": ..., "choice": ... / "probabilities": ... / "answer_confidence": ...}}
    var_correct = {}
    var_total = {}
    exact_match = 0
    total_states = len(results)

    for ci, res in results.items():
        state, qs, gold = rows[ci]
        ans = res.get("answers", {})
        wf = gold.get("_wf")
        all_correct = True

        for qid, qdef in qs.items():
            if qid not in gold:
                continue
            gold_idx = gold[qid]["idx"]
            qans = ans.get(qid, {})
            qtype = qdef.get("type")

            # Determine predicted index
            pred_idx = None
            if qtype == "choice":
                # criteria keys: e.g. {"none": ..., "engine": ...}
                keys = list(qdef.get("criteria", {}).keys())
                pred_choice = qans.get("choice")
                if pred_choice in keys:
                    pred_idx = keys.index(pred_choice)
                elif "probabilities" in qans:
                    probs = qans["probabilities"]
                    best_k = max(keys, key=lambda k: probs.get(k, 0))
                    pred_idx = keys.index(best_k)
            elif qtype == "score":
                # score: 0, 1, 2, ...
                crit = qdef.get("criteria", [])
                score_val = qans.get("score")
                if score_val is not None:
                    pred_idx = min(len(crit)-1, max(0, int(round(score_val))))
            elif qtype == "noul":
                crit = list(qdef.get("criteria", {}).keys()) # ["true", "false"]
                noul_val = qans.get("noul", 0.5)
                pred_idx = 0 if noul_val >= 0.5 else 1

            is_right = (pred_idx == gold_idx)
            var_correct[qid] = var_correct.get(qid, 0) + (1 if is_right else 0)
            var_total[qid] = var_total.get(qid, 0) + 1
            if not is_right:
                all_correct = False

        if all_correct:
            exact_match += 1

    print("\n=== Per-Variable Accuracy ===")
    total_q = sum(var_total.values())
    total_corr = sum(var_correct.values())
    mean_acc = total_corr / total_q if total_q else 0
    exact_acc = exact_match / total_states if total_states else 0

    for qid in sorted(var_total.keys()):
        acc = var_correct[qid] / var_total[qid]
        print(f"  {qid:12s}: {acc:.3f} ({var_correct[qid]}/{var_total[qid]})")

    print(f"\nMean Variable Accuracy : {mean_acc:.3f}")
    print(f"Exact State Accuracy   : {exact_acc:.3f} ({exact_match}/{total_states})")

    out_file = os.path.join(ROOT, "results", "joint_cand29_evaluation.json")
    with open(out_file, "w") as f:
        json.dump({
            "mean_variable_accuracy": mean_acc,
            "exact_state_accuracy": exact_acc,
            "per_variable": {qid: var_correct[qid]/var_total[qid] for qid in var_total},
            "cases_evaluated": total_states,
            "errors": len(errors)
        }, f, indent=2)
    print(f"Wrote {out_file}")

if __name__ == "__main__":
    main()
