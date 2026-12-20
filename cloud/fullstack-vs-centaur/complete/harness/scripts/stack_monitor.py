#!/usr/bin/env python3
"""Multi-namespace kubelet /stats/summary monitor for CPU, RSS, and working set."""
import json, os, signal, subprocess, sys, time

stop = False
def _sig(signum, frame):
    global stop
    stop = True
signal.signal(signal.SIGTERM, _sig)
signal.signal(signal.SIGINT, _sig)

namespaces = [x.strip() for x in sys.argv[1].split(",") if x.strip()]
out_file = sys.argv[2]
mode = sys.argv[3] if len(sys.argv) > 3 else "loop"
node = os.environ["SERVER_NODE"]

def sample_once():
    raw = subprocess.check_output(
        ["kubectl", "get", "--raw", f"/api/v1/nodes/{node}/proxy/stats/summary"],
        stderr=subprocess.DEVNULL,
    )
    data = json.loads(raw)
    pods = {}
    tot_rss = 0
    tot_ws = 0
    for p in data.get("pods", []):
        ref = p.get("podRef", {})
        ns = ref.get("namespace", "")
        if ns not in namespaces:
            continue
        pname = ref.get("name", "")
        containers = {}
        prss = 0
        pws = 0
        for c in p.get("containers", []):
            cm = c.get("memory", {})
            cc = c.get("cpu", {})
            r = cm.get("rssBytes", 0) or 0
            w = cm.get("workingSetBytes", 0) or 0
            prss += r
            pws += w
            containers[c["name"]] = {
                "rss_mib": round(r / 1048576, 2),
                "working_set_mib": round(w / 1048576, 2),
                "cpu_nanocores": cc.get("usageNanoCores", 0) or 0,
                "cpu_core_ns": cc.get("usageCoreNanoSeconds", 0) or 0,
                "cpu_ts": cc.get("time", ""),
            }
        tot_rss += prss
        tot_ws += pws
        pods[f"{ns}/{pname}"] = {
            "pod_rss_mib": round(prss / 1048576, 2),
            "pod_working_set_mib": round(pws / 1048576, 2),
            "containers": containers,
        }
    return {
        "ts": time.time(),
        "total_rss_mib": round(tot_rss / 1048576, 2),
        "total_working_set_mib": round(tot_ws / 1048576, 2),
        "pods": pods,
    }

def pod_health():
    restarts = 0
    oom = 0
    details = {}
    for ns in namespaces:
        try:
            raw = subprocess.check_output(["kubectl", "-n", ns, "get", "pods", "-o", "json"], stderr=subprocess.DEVNULL)
            for pj in json.loads(raw).get("items", []):
                pname = pj["metadata"]["name"]
                for cs in (pj.get("status", {}).get("containerStatuses", []) or []):
                    rc = cs.get("restartCount", 0) or 0
                    restarts += rc
                    ok = 0
                    if (cs.get("lastState", {}).get("terminated", {}) or {}).get("reason") == "OOMKilled":
                        ok += 1
                    if (cs.get("state", {}).get("terminated", {}) or {}).get("reason") == "OOMKilled":
                        ok += 1
                    oom += ok
                    details[f"{ns}/{pname}/{cs['name']}"] = {"ready": bool(cs.get("ready")), "restarts": rc, "oom_killed": ok}
        except Exception:
            pass
    return restarts, oom, details

if mode == "once":
    s = sample_once()
    r, o, d = pod_health()
    s["restarts"] = r
    s["oom_killed"] = o
    s["container_health"] = d
    with open(out_file, "w") as f:
        json.dump(s, f, indent=2)
    sys.exit(0)

samples = []
peak_rss = 0.0
peak_ws = 0.0
peak_sample = None
while not stop:
    try:
        s = sample_once()
        samples.append(s)
        if s["total_rss_mib"] > peak_rss:
            peak_rss = s["total_rss_mib"]
            peak_sample = s
        if s["total_working_set_mib"] > peak_ws:
            peak_ws = s["total_working_set_mib"]
    except Exception:
        pass
    for _ in range(10):
        if stop:
            break
        time.sleep(0.1)

# Compute average CPU cores across first->last sample per container
avg_cpu_cores = {}
total_avg_cpu = 0.0
if len(samples) >= 2:
    s0, s1 = samples[0], samples[-1]
    dt = s1["ts"] - s0["ts"]
    if dt > 0:
        for pk, pv1 in s1["pods"].items():
            pv0 = s0["pods"].get(pk, {})
            for cn, c1 in pv1["containers"].items():
                c0 = pv0.get("containers", {}).get(cn)
                if c0 and c1["cpu_core_ns"] >= c0["cpu_core_ns"]:
                    cores = (c1["cpu_core_ns"] - c0["cpu_core_ns"]) / (dt * 1e9)
                    avg_cpu_cores[f"{pk}/{cn}"] = round(cores, 4)
                    total_avg_cpu += cores

r, o, d = pod_health()
res = {
    "namespaces": namespaces,
    "num_samples": len(samples),
    "peak_rss_mib": round(peak_rss, 2),
    "peak_working_set_mib": round(peak_ws, 2),
    "total_avg_cpu_cores": round(total_avg_cpu, 4),
    "avg_cpu_cores_per_container": avg_cpu_cores,
    "restarts": r,
    "oom_killed": o,
    "container_health": d,
    "peak_sample": peak_sample,
    "last_sample": samples[-1] if samples else None,
}
with open(out_file, "w") as f:
    json.dump(res, f, indent=2)
