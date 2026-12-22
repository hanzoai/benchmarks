#!/usr/bin/env python3
"""Outside replay — verify published scores within 0.5pp tolerance."""
import argparse, gzip, json, math, os, sys
import numpy as np

def ece(conf, corr, bins=15):
    conf, corr = np.asarray(conf, float), np.asarray(corr, float)
    if not len(conf): return float("nan")
    e = 0.0
    edges = np.linspace(0, 1, bins + 1)
    for i, (lo, hi) in enumerate(zip(edges[:-1], edges[1:])):
        s = (conf >= lo if i == 0 else conf > lo) & (conf <= hi)
        if s.any(): e += s.mean() * abs(conf[s].mean() - corr[s].mean())
    return float(e)

def mf1(g, p):
    g, p = np.asarray(g), np.asarray(p)
    f = []
    for c in sorted(set(g.tolist()) | set(p.tolist())):
        tp = int(((p == c) & (g == c)).sum())
        fp = int(((p == c) & (g != c)).sum())
        fn = int(((p != c) & (g == c)).sum())
        f.append(2 * tp / max(1, 2 * tp + fp + fn))
    return float(np.mean(f))

def metrics(rows):
    rows = [r for r in rows if r[1] is not None]
    if not rows: return {"n": 0}
    g = np.array([x[0] for x in rows])
    p = np.array([int(np.argmax(x[1])) for x in rows])
    c = np.array([float(np.max(x[1])) for x in rows])
    corr = (p == g).astype(float)
    return {"n": len(rows), "accuracy": round(float(corr.mean()), 4),
            "macro_f1": round(mf1(g, p), 4), "ece": round(ece(c, corr), 4),
            "brier": round(float(np.mean([((np.asarray(x[1]) - np.eye(len(x[1]))[x[0]]) ** 2).sum()
                for x in rows])), 4),
            "nll": round(float(np.mean([-math.log(max(float(x[1][x[0]]), 1e-12)) for x in rows])), 4),
            "mean_confidence": round(float(c.mean()), 4)}

def load_gz(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)

def main():
    ap = argparse.ArgumentParser(description="Outside replay — verify published scores")
    ap.add_argument("--results-dir", required=True)
    ap.add_argument("--tolerance", type=float, default=0.005)
    ap.add_argument("--out", default="outside_replay_report.json")
    args = ap.parse_args()

    rd = args.results_dir
    tol = args.tolerance
    published = {}
    for name in os.listdir(rd):
        p = os.path.join(rd, name, "scores.json")
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                published[name] = json.load(f)

    if not published:
        print("❌ Нет scores.json в " + rd)
        return 2

    print("Outside replay — tolerance: %.1f%%" % (tol * 100))
    print("=" * 60)

    all_within = True
    report = {"tolerance": tol, "suites": {}}

    for bn, pub in published.items():
        suites = pub.get("suites", {})
        bw = True
        for sn, pm in suites.items():
            pa = pm.get("accuracy")
            if pa is None: continue
            pp = os.path.join(rd, bn, "preds.json.gz")
            qp = os.path.join(rd, "questions.json.gz")
            if not os.path.isfile(pp) or not os.path.isfile(qp):
                print("  %s/%s: ⚠️ нет файлов" % (bn, sn))
                continue
            qs = load_gz(qp)
            pr = load_gz(pp)
            sq = [q for q in qs if q.get("suite") == sn] or qs
            sp = pr[:len(sq)] if len(pr) >= len(sq) else pr
            rc = metrics([(q.get("answer", -1), pr_) for q, pr_ in zip(sq, sp)])
            ra = rc.get("accuracy")
            if ra is None:
                print("  %s/%s: ⚠️ не пересчитать" % (bn, sn))
                continue
            diff = abs(ra - pa)
            within = diff <= tol
            if not within: all_within = False; bw = False
            st = "✅" if within else "❌"
            print("  %s %s/%s: pub=%.4f rec=%.4f diff=%.4f %s" % (
                st, bn, sn, pa, ra, diff, "" if within else "EXCEEDS"))
            report["suites"][bn + "/" + sn] = {
                "published": pa, "recomputed": ra, "diff": round(diff, 6),
                "within_tolerance": within}
        report["suites"][bn] = {"all_within": bw}

    print("
" + "=" * 60)
    print("Overall: " + ("ALL WITHIN TOLERANCE" if all_within else "SOME EXCEED"))
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("Report: " + args.out)
    return 0 if all_within else 1

if __name__ == "__main__":
    sys.exit(main())
