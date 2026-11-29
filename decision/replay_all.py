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
