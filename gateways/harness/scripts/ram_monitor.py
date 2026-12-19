#!/usr/bin/env python3
import json, os, subprocess, sys, time, signal

stop = False
def handle_sig(signum, frame):
    global stop
    stop = True
signal.signal(signal.SIGTERM, handle_sig)
signal.signal(signal.SIGINT, handle_sig)

pod_name = sys.argv[1]
out_file = sys.argv[2]
mode = sys.argv[3] if len(sys.argv) > 3 else "loop"
ns = os.environ.get("NS", "bench-gateways")

def sample_once():
    raw = subprocess.check_output(
        ["kubectl", "get", "--raw", f"/api/v1/nodes/{os.environ.get('SERVER_NODE', 'server-node')}/proxy/stats/summary"],
        stderr=subprocess.DEVNULL
    )
    data = json.loads(raw)
    for p in data.get("pods", []):
        ref = p.get("podRef", {})
        if ref.get("namespace") == ns and ref.get("name") == pod_name:
            mem = p.get("memory", {})
            containers = {}
            rss_sum = 0
            ws_sum = 0
            for c in p.get("containers", []):
                cm = c.get("memory", {})
                r = cm.get("rssBytes", 0) or 0
                w = cm.get("workingSetBytes", 0) or 0
                rss_sum += r
                ws_sum += w
                containers[c["name"]] = {
                    "rss_mib": round(r / (1024 * 1024), 2),
                    "working_set_mib": round(w / (1024 * 1024), 2),
                }
            pod_rss = (mem.get("rssBytes", 0) or 0)
            pod_ws = (mem.get("workingSetBytes", 0) or 0)
            return {
                "ts": time.time(),
                "pod_rss_mib": round(max(pod_rss, rss_sum) / (1024 * 1024), 2),
                "pod_working_set_mib": round(max(pod_ws, ws_sum) / (1024 * 1024), 2),
                "containers": containers,
            }
    return None

if mode == "once":
    s = sample_once()
    with open(out_file, "w") as f:
        json.dump(s or {}, f, indent=2)
    sys.exit(0)

samples = []
peak_rss = 0.0
peak_ws = 0.0
while not stop:
    try:
        s = sample_once()
        if s:
            samples.append(s)
            if s["pod_rss_mib"] > peak_rss:
                peak_rss = s["pod_rss_mib"]
            if s["pod_working_set_mib"] > peak_ws:
                peak_ws = s["pod_working_set_mib"]
    except Exception:
        pass
    for _ in range(10):
        if stop:
            break
        time.sleep(0.1)

# Get pod restart / OOM status
restarts = 0
oom_killed = 0
try:
    raw = subprocess.check_output(
        ["kubectl", "-n", ns, "get", "pod", pod_name, "-o", "json"],
        stderr=subprocess.DEVNULL
    )
    pj = json.loads(raw)
    for cs in pj.get("status", {}).get("containerStatuses", []):
        restarts += cs.get("restartCount", 0)
        if cs.get("lastState", {}).get("terminated", {}).get("reason") == "OOMKilled":
            oom_killed += 1
        if cs.get("state", {}).get("terminated", {}).get("reason") == "OOMKilled":
            oom_killed += 1
except Exception:
    pass

result = {
    "pod": pod_name,
    "num_samples": len(samples),
    "peak_rss_mib": round(peak_rss, 2),
    "peak_working_set_mib": round(peak_ws, 2),
    "restarts": restarts,
    "oom_killed": oom_killed,
    "last_sample": samples[-1] if samples else None,
}
with open(out_file, "w") as f:
    json.dump(result, f, indent=2)
