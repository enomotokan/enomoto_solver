"""選びの集計 (README 9.2 節): python3 score.py res_sel.jsonl [秒 300]。解の隙間の積分 (解がない間は 1、z* は ../rel240g_20261228/solu.json) を腕ごとに出す"""
import json, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent; Z = json.load(open(D.parent / "rel240g_20261228/solu.json")); T = float(sys.argv[2]) if len(sys.argv) > 2 else 300.0
g = lambda z, b: 0.0 if z == b else min(1.0, abs(z - b) / max(abs(z), abs(b)))  # noqa: E731
Q, seen = defaultdict(dict), []
for r in map(json.loads, open(sys.argv[1])):
    b = Z[r["name"].split("@")[0]]["value"]; t0, cur, s = 0.0, 1.0, 0.0
    for t, z, _ in sorted(r["inc"]) + ([(min(T, r["time"]), r["objective"], "end")] if r.get("objective") is not None and r.get("time") else []):
        t = min(t, T); s += cur * max(0.0, t - t0); t0 = max(t0, t); cur = min(cur, g(z, b))
    s += cur * (T - t0); Q[r["name"], r["seed"]][r["arm"]] = (s / T, r.get("objective"), r["status"], r.get("time"))
    if r["arm"] not in seen: seen.append(r["arm"])
full = [k for k in sorted(Q) if len(Q[k]) == len(seen)]
for k in sorted(Q): print(k[0], k[1], " | ".join(f"{a}: {Q[k][a][0]:.4f} ({Q[k][a][1]}, {Q[k][a][2]}, {Q[k][a][3] or 0:.0f}s)" for a in seen if a in Q[k]))
print("そろった組", len(full), {a: round(sum(Q[k][a][0] for k in full) / max(1, len(full)), 4) for a in seen})
