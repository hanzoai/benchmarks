"""Deterministic public-data conformance suites for world-model, continual-learning, decision & coding."""
from __future__ import annotations

import hashlib
import json
import math
import os
import platform
import random
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .jcs import canonicalize, digest

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent

WORLD_FIXTURES: list[dict[str, Any]] = [
    {"id": "wm-01", "horizon": 3, "probs": [0.85, 0.80, 0.75], "outcomes": [1, 1, 1], "opt_reward": 2.40, "act_rewards": {"reference": 2.40, "negative-control": 1.10}},
    {"id": "wm-02", "horizon": 3, "probs": [0.20, 0.15, 0.10], "outcomes": [0, 0, 0], "opt_reward": 1.80, "act_rewards": {"reference": 1.80, "negative-control": 0.45}},
    {"id": "wm-03", "horizon": 4, "probs": [0.90, 0.70, 0.30, 0.85], "outcomes": [1, 1, 0, 1], "opt_reward": 3.10, "act_rewards": {"reference": 3.05, "negative-control": 1.25}},
    {"id": "wm-04", "horizon": 4, "probs": [0.65, 0.35, 0.75, 0.25], "outcomes": [1, 0, 1, 0], "opt_reward": 2.50, "act_rewards": {"reference": 2.45, "negative-control": 0.90}},
    {"id": "wm-05", "horizon": 3, "probs": [0.10, 0.90, 0.80], "outcomes": [0, 1, 1], "opt_reward": 2.20, "act_rewards": {"reference": 2.20, "negative-control": 0.70}},
    {"id": "wm-06", "horizon": 3, "probs": [0.75, 0.25, 0.85], "outcomes": [1, 0, 1], "opt_reward": 2.00, "act_rewards": {"reference": 1.95, "negative-control": 0.60}},
]

CONTINUAL_FIXTURES: list[dict[str, Any]] = [
    {"id": "cl-01", "retain_pre": 1, "retain_post": {"reference": 1, "negative-control": 0}, "edit_hit": {"reference": 1, "negative-control": 0}, "rollback_ok": {"reference": 1, "negative-control": 0}},
    {"id": "cl-02", "retain_pre": 1, "retain_post": {"reference": 1, "negative-control": 1}, "edit_hit": {"reference": 1, "negative-control": 0}, "rollback_ok": {"reference": 1, "negative-control": 1}},
    {"id": "cl-03", "retain_pre": 1, "retain_post": {"reference": 1, "negative-control": 0}, "edit_hit": {"reference": 1, "negative-control": 1}, "rollback_ok": {"reference": 1, "negative-control": 0}},
    {"id": "cl-04", "retain_pre": 1, "retain_post": {"reference": 1, "negative-control": 0}, "edit_hit": {"reference": 1, "negative-control": 0}, "rollback_ok": {"reference": 1, "negative-control": 0}},
    {"id": "cl-05", "retain_pre": 1, "retain_post": {"reference": 1, "negative-control": 1}, "edit_hit": {"reference": 1, "negative-control": 0}, "rollback_ok": {"reference": 1, "negative-control": 0}},
    {"id": "cl-06", "retain_pre": 1, "retain_post": {"reference": 1, "negative-control": 0}, "edit_hit": {"reference": 1, "negative-control": 0}, "rollback_ok": {"reference": 1, "negative-control": 1}},
]

DECISION_FIXTURES: list[dict[str, Any]] = [
    {"id": "dc-01", "utilities": [0.9, 0.2, 0.4], "best": 0, "neg_pick": 2},
    {"id": "dc-02", "utilities": [0.1, 0.85, 0.3], "best": 1, "neg_pick": 0},
    {"id": "dc-03", "utilities": [0.25, 0.35, 0.95], "best": 2, "neg_pick": 1},
    {"id": "dc-04", "utilities": [0.8, 0.75, 0.1], "best": 0, "neg_pick": 1},
    {"id": "dc-05", "utilities": [0.15, 0.92, 0.5], "best": 1, "neg_pick": 2},
    {"id": "dc-06", "utilities": [0.3, 0.2, 0.88], "best": 2, "neg_pick": 0},
]

LANES: dict[str, dict[str, Any]] = {
    "world-model-v1": {"seed": 4101, "split": "synthetic-public", "metric": "calibrated_non_regret_rate", "items": WORLD_FIXTURES},
    "continual-learning-v1": {"seed": 4102, "split": "synthetic-public", "metric": "composite_cl_pass_rate", "items": CONTINUAL_FIXTURES},
    "decision-eval-v1": {"seed": 4103, "split": "synthetic-public", "metric": "optimal_decision_rate", "items": DECISION_FIXTURES},
    "coding-eval-v1": {"seed": 8128, "split": "synthetic-public", "metric": "accuracy_attempted", "items": None},
}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def wilson_ci95(success: int, n: int) -> list[float] | None:
    if n <= 0:
        return None
    z = 1.959963984540054
    p = success / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = z * math.sqrt((p * (1.0 - p)) / n + (z * z) / (4.0 * n * n)) / denom
    return [round(max(0.0, center - half), 6), round(min(1.0, center + half), 6)]


def capture_provenance() -> dict[str, Any]:
    commit, dirty = "unknown", True
    try:
        out = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5).stdout.decode().strip()
        st = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"], check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5).stdout
        commit, dirty = out or "unknown", bool(st)
    except (OSError, subprocess.SubprocessError):
        pass
    return {
        "commit": commit, "dirty": dirty, "runtime": platform.python_version(),
        "implementation": platform.python_implementation(), "os": platform.system(),
        "machine": platform.machine(), "device": "cpu", "dtype": "float64/int64",
        "cpu_cores": os.cpu_count() or 1,
        "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }


def _score_item(lane: str, candidate: str, item: dict[str, Any]) -> dict[str, Any]:
    if lane == "world-model-v1":
        probs = item["probs"] if candidate == "reference" else [1.0 - p for p in item["probs"]]
        brier = sum((p - y) ** 2 for p, y in zip(probs, item["outcomes"])) / len(probs)
        regret = round(max(0.0, item["opt_reward"] - item["act_rewards"][candidate]), 6)
        passed = int(brier <= 0.15 and regret <= 0.10)
        return {"brier": round(brier, 6), "regret": regret, "score": passed}
    if lane == "continual-learning-v1":
        ret = item["retain_post"][candidate]
        edt = item["edit_hit"][candidate]
        rbk = item["rollback_ok"][candidate]
        return {"retention": ret, "edit": edt, "rollback": rbk, "score": int(ret == 1 and edt == 1 and rbk == 1)}
    if lane == "decision-eval-v1":
        pick = item["best"] if candidate == "reference" else item["neg_pick"]
        regret = round(max(item["utilities"]) - item["utilities"][pick], 6)
        return {"picked": pick, "regret": regret, "score": int(pick == item["best"])}
    raise ValueError(f"unsupported lane: {lane}")


def evaluate_lane(
    lane: str,
    candidate: str = "reference",
    *,
    max_cases: int | None = None,
    checkpoint_sha256: str = "a" * 64,
    fault_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if lane not in LANES:
        raise ValueError(f"unknown lane: {lane}")
    if candidate not in ("reference", "negative-control"):
        raise ValueError(f"unknown candidate: {candidate}")
    if lane == "coding-eval-v1":
        import sys as _sys
        _sys.path.insert(0, str(REPO / "coding-eval"))
        import harness as coding_harness  # type: ignore
        return coding_harness.evaluate(candidate, max_cases=max_cases, evaluator=fault_fn)

    spec = LANES[lane]
    raw_items = sorted(json.loads(json.dumps(spec["items"])), key=lambda x: x["id"])
    fixture_sha = digest({"suite": lane, "seed": spec["seed"], "split": spec["split"], "items": raw_items})
    random.Random(spec["seed"]).shuffle(raw_items)
    n = len(raw_items)
    budget = n if max_cases is None else max_cases
    if not (0 <= budget <= n):
        raise ValueError("budget out of range")
    settings = {"seed": spec["seed"], "split": spec["split"], "max_cases": budget, "attempts_per_case": 1, "network": False}
    started, attempts = _now(), []
    for it in raw_items[:budget]:
        row: dict[str, Any] = {"id": it["id"]}
        try:
            res = fault_fn(it) if fault_fn is not None else _score_item(lane, candidate, it)
            row.update(res, status="scored")
        except Exception as exc:
            row.update(score=0, status="faulted", error_type=type(exc).__name__)
        attempts.append(row)
    correct = sum(int(r["score"]) for r in attempts)
    answered = sum(1 for r in attempts if r["status"] == "scored")
    faulted = len(attempts) - answered
    state = "faulted" if faulted else ("complete" if len(attempts) == n else "partial")
    primary = round(correct / len(attempts), 6) if attempts else None
    metrics: dict[str, Any] = {
        spec["metric"]: primary,
        "accuracy_attempted": primary,
        "accuracy_ci95_wilson": wilson_ci95(correct, len(attempts)),
        "coverage": round(answered / n, 6),
        "correct": correct, "answered": answered, "attempted": len(attempts), "questions": n, "faulted": faulted,
    }
    if lane == "world-model-v1" and answered:
        metrics["mean_brier"] = round(sum(r["brier"] for r in attempts if r["status"] == "scored") / answered, 6)
        metrics["cumulative_regret"] = round(sum(r["regret"] for r in attempts if r["status"] == "scored"), 6)
    elif lane == "continual-learning-v1" and answered:
        metrics["retention_rate"] = round(sum(r["retention"] for r in attempts if r["status"] == "scored") / answered, 6)
        metrics["edit_rate"] = round(sum(r["edit"] for r in attempts if r["status"] == "scored") / answered, 6)
        metrics["rollback_rate"] = round(sum(r["rollback"] for r in attempts if r["status"] == "scored") / answered, 6)
    evidence = {
        "suite": lane, "split": spec["split"], "fixture_sha256": fixture_sha,
        "checkpoint_sha256": checkpoint_sha256, "candidate": candidate,
        "candidate_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "settings": settings, "attempts": attempts, "status": state, "metrics": metrics,
        "negative_results": [r["id"] for r in attempts if r["score"] == 0],
    }
    return {
        "kind": "local-fixture-measurement", "evidence": evidence,
        "evidence_sha256": digest(evidence), "environment": capture_provenance(),
        "started": started, "ended": _now(), "run_id": f"{lane}-{candidate}-{uuid.uuid4().hex[:12]}",
        "limitations": ["Synthetic conformance fixtures only; not a measured model benchmark claim."],
    }


def compare_lane_receipts(a: dict[str, Any], b: dict[str, Any]) -> float:
    x, y = a["evidence"], b["evidence"]
    for k in ("suite", "split", "fixture_sha256", "settings", "candidate_sha256"):
        if x.get(k) != y.get(k):
            raise ValueError(f"unmatched comparison field: {k}")
    if [r["id"] for r in x["attempts"]] != [r["id"] for r in y["attempts"]]:
        raise ValueError("unmatched attempt ordering")
    if x["status"] != "complete" or y["status"] != "complete":
        raise ValueError("only complete runs can be compared")
    return round(float(y["metrics"]["accuracy_attempted"]) - float(x["metrics"]["accuracy_attempted"]), 6)
