"""固定率の下限 0 の集計: python3 agg.py。問題ごとに種の (秒 + 1) の対数の比の平均。10teams とほかを分ける"""
import json, math
from collections import Counter, defaultdict
R = {(r["tag"], r["problem"], r["seed"]): r["result"] for r in map(json.loads, open("res.jsonl"))}
print(Counter((k[0], v["status"]) for k, v in R.items()))
for t in ("t1", "t4"):
    A, B = "rrc_def_" + t, "rrc_z_" + t; G = defaultdict(list); n = [0, 0]
    for (tag, p, s), a in R.items():
        if tag != A or (B, p, s) not in R: continue
        b = R[B, p, s]; ok = [x["status"] == "optimal" for x in (a, b)]; n[0] += ok[0]; n[1] += ok[1]
        ta, tb = (x["time"] if o else 60.0 for x, o in zip((a, b), ok))
        G[p].append((math.log((tb + 1) / (ta + 1)), a.get("nodes") == b.get("nodes"), round(ta, 1), round(tb, 1)))
    print(t, "解けた", *n)
    M = {p: sum(x[0] for x in v) / len(v) for p, v in G.items()}
    g = lambda P: (len(P), round(math.exp(sum(M[p] for p in P) / len(P)), 4))
    T = [p for p in M if p.startswith("10teams")]; O = [p for p in M if p not in T]
    print("  10teams", g(T), " ほか", g(O), " 全部", g(list(M)))
    for v in ("×1", "q1", "q2"):
        P = [p for p in O if (p.split("__")[1] if "__" in p else "×1") == v]
        if P: print("  ほか", v, g(P))
    for p in sorted(M, key=M.get):
        if any(not x[1] for x in G[p]): print("   ", p, round(math.exp(M[p]), 3), [(x[2], x[3]) for x in sorted(G[p], key=str)])
O = defaultdict(set)
for (t, p, s), r in R.items():
    if r["status"] == "optimal": O[p.split("__")[0] if False else p].add(round(r["objective"], 5))
print("最適値の食い違い", {p: v for p, v in O.items() if max(v) - min(v) > 1e-4 * max(1, abs(max(v)))})
