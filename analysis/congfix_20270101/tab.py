"""python3 tab.py 札...: 既定 d と CONGFIX c の秒・ノード・下界の表と幾何平均"""
import json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
for tag in sys.argv[1:]:
    R = {(r["problem"], r["var"], r["arm"]): r for r in map(json.loads, open(D / f"{tag}.jsonl"))}; K = sorted({k[:2] for k in R if k[:2] + ("c",) in R and k[:2] + ("d",) in R}); L = {}; print("##", tag)
    for k in K:
        d, c = R[k + ("d",)], R[k + ("c",)]; same = all(d.get(x) == c.get(x) for x in ("status", "nodes", "objective", "bound"))
        print(*k, d["status"], c["status"], "秒 %.2f %.2f" % (d.get("time", -1), c.get("time", -1)), "目的", d.get("objective"), c.get("objective"), "下界", d.get("bound"), c.get("bound"), "ノード", d.get("nodes"), c.get("nodes"), "固定", c["cf"], "一致" if same else "違う")
        if d["status"] == c["status"] == "optimal": L.setdefault(k[0], []).append((d["time"], c["time"]))
    for f in (0.0, 1.0):
        q = [math.log((c + f) / (d + f)) for v in L.values() for d, c in v]
        if q: print(f"秒の幾何平均の比 (秒に {f:g} を足す) %.4f、組 {len(q)}" % math.exp(sum(q) / len(q)))
