"""追加の 26 問 (種 1、300 秒) と確かめ、並べ替えた P58 (形のある組だけ) の集計。python3 tab_ext.py"""
import json, math, statistics as st
R = {(x["tag"], x["problem"], x["seed"], x["nt"]): x["result"] for x in map(json.loads, open("res.jsonl"))}
def ci(v):
    m = st.mean(v); s = 1.96 * st.stdev(v) / math.sqrt(len(v)); return f"{math.exp(m):.3f} ({math.exp(m-s):.3f}〜{math.exp(m+s):.3f})"
E = json.load(open("jobs_ext.json")); PS = list(dict.fromkeys(j[0] for j in E))
for nt in (1, 4):
    for t in ("cnt", "alns"):
        v = []; n = 0; so = [0, 0]; g = []; b = []; ns = [0, 0]
        for p in PS:
            a, c = R.get(("def", p, 1, nt)), R.get((t, p, 1, nt))
            if c is None: n += 1; v.append(0.0); so[0] += a["status"] == "optimal"; so[1] += a["status"] == "optimal"; continue
            v.append(math.log((c["time"] + 10) / (a["time"] + 10)))
            so[0] += a["status"] == "optimal"; so[1] += c["status"] == "optimal"
            x, y = a.get("objective"), c.get("objective"); ns[0] += x is None; ns[1] += y is None
            if x is not None and y is not None and abs(x - y) > 1e-4 * max(1e-3, abs(x)): (g if y < x else b).append(f"{p} {x:.6g}→{y:.6g}")
        print(f"## {nt}T {t}: 26 問 (1 と置いた {n}) 比 {ci(v)} 解けた {so[0]}→{so[1]} 解なし {ns[0]}→{ns[1]}\n  良い {len(g)}: {'、'.join(g)}\n  悪い {len(b)}: {'、'.join(b)}")
Q = {(x["tag"], x["problem"]): x["result"] for x in map(json.loads, open("res_p58.jsonl"))}
P = list(dict.fromkeys(j[0] for j in json.load(open("jobs_p58.json"))))
T = {t: [] for t in ("cnt", "alns")}
for t in T:
    for s in ("_q1", "_q2"):
        v = [math.log((Q[(t, f)]["time"] + 10) / (Q[("def", f)]["time"] + 10)) if (t, f := f"/home/user/perm_mps/{p}{s}.mps") in Q else 0.0 for p in P]
        print(f"## P58{s} {t}: 回した {sum(x != 0 for x in v)} 問、残りは 1: {ci(v)}")
