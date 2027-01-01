"""python3 tab3.py 札...: 3 腕 (d 既定・a all・g 1) の秒。問題ごとの比と、問題・並べ替えの組の上の比の log の平均・標準誤差。g が捨てて d と同じ道筋の問題では、g/d が同じ計算の揺れになる。"""
import json, math, statistics as st, sys
from pathlib import Path
D = Path(__file__).resolve().parent; T = {}
for t in sys.argv[1:]: T |= {(r["problem"], r["var"], r["arm"]): r for r in map(json.loads, open(D / f"{t}.jsonl"))}
P = sorted({k[0] for k in T}); M = {"a": [], "g": []}
def f(q): m = st.mean(q); e = st.stdev(q) / math.sqrt(len(q)) if len(q) > 1 else float("nan"); return f"{math.exp(m):.3f} (±1 誤差 {math.exp(m - e):.3f}〜{math.exp(m + e):.3f}、{sum(x < 0 for x in q)} 勝 {sum(x > 0 for x in q)} 敗)"
for p in P:
    V = sorted({k[1] for k in T if k[0] == p and all((p, k[1], a) in T for a in "dag")}); print(p)
    for v in V: print("  ", v, " ".join("%s %.2f%s n%s" % (a, T[p, v, a]["time"], "" if T[p, v, a]["status"] == "optimal" else "(切)", T[p, v, a]["nodes"]) for a in "dag"), "固定", T[p, v, "a"]["cf"], "g の使用", T[p, v, "g"].get("used"))
    for a in "ag":
        q = [math.log(T[p, v, a]["time"] / T[p, v, "d"]["time"]) for v in V]
        if q: M[a].append(st.mean(q)); print("   ", {"a": "all/既定", "g": "1/既定  "}[a], f(q))
for a in "ag": print("問題ごとの平均の平均", {"a": "all", "g": "1"}[a], f(M[a]))
print("誤答の候補 (最適値の食い違い):", [(k, r["objective"]) for k, r in T.items() if r["status"] == "optimal" and T.get((k[0], k[1], "d"), r)["status"] == "optimal" and abs(r["objective"] - T.get((k[0], k[1], "d"), r)["objective"]) > 1.1e-4 * abs(r["objective"])])
