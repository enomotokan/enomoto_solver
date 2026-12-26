"""res.jsonl の秒・ノードの比 (腕 ÷ 既定、(値+10) の相乗平均) と、root.jsonl で根の道筋が既定と変わった問題。python3 sum.py"""
import collections, json, math, random
from pathlib import Path
D = Path(__file__).resolve().parent
rd = lambda f: [json.loads(l) for l in open(D / f)] if (D / f).exists() else []
gm = lambda L: math.exp(sum(L) / len(L))
R = {(r["p"], r["s"], r["th"], r["a"]): r for r in rd("res.jsonl")}
def ci(G):
    ks = list(G); rnd = random.Random(1); b = sorted(gm([x for k in rnd.choices(ks, k=len(ks)) for x in G[k]]) for _ in range(2000))
    return f"{gm([x for g in G.values() for x in g]):.3f} [{b[50]:.3f}, {b[1949]:.3f}]"
for th in (1, 4):
    for a in ("r", "s", "rs"):
        T = collections.defaultdict(list); N = collections.defaultdict(list); n0 = n1 = 0
        for (p, s, t, x), r in R.items():
            z = R.get((p, s, th, "0"))
            if t != th or x != a or not z: continue
            u, v = z["result"], r["result"]; n0 += u["status"] == "optimal"; n1 += v["status"] == "optimal"
            T[p].append(math.log((min(v.get("time", r["tl"]), r["tl"]) + 10) / (min(u.get("time", r["tl"]), r["tl"]) + 10)))
            if u["status"] == v["status"] == "optimal": N[p].append(math.log((v["nodes"] + 10) / (u["nodes"] + 10)))
        if not T: continue
        print(f"## {th}T {a}: 秒 {ci(T)} ノード {ci(N) if N else '-'} 解けた {n0} → {n1} / {sum(map(len, T.values()))}")
        for p in sorted(T, key=lambda p: gm(T[p])): print(f"  {p:28} 秒 {gm(T[p]):.3f} ノード {gm(N[p]) if N[p] else float('nan'):.3f}", *(f"{R[p, s, th, '0']['result'].get('time', 0):.1f}→{R[p, s, th, a]['result'].get('time', 0):.1f}" for s in (1, 2, 3) if (p, s, th, a) in R))
Q = {(r["p"], r["s"], r["a"]): r for r in rd("root.jsonl")}
print("\n根 (既定と道筋の違うもの): 腕 obj0→既定の obj1→腕の obj1 (差の閉じ具合の代わりに obj1 の差 ÷ 既定の伸び)、ループの秒、500 越え")
for (p, s, a), r in sorted(Q.items(), key=lambda t: (t[0][2], t[0][0])):
    z = Q.get((p, s, "0"))
    if a == "0" or not z: continue
    u, v = z["root"], r["root"]
    if not u or not v:
        if bool(u) != bool(v) or r["over500"] or r["newcuts"]: print(f"  {a} {p:28} 終わりの行なし 既定 {bool(u)} 腕 {bool(v)} 新 {r['newcuts']} 500越 {r['over500']}")
        continue
    if u["tk_loop"] == v["tk_loop"]: continue
    if u["obj1"] == v["obj1"] and not r["newcuts"] and not r["over500"]: print("  !", a, p, "新しいカットなしで手間が違う", u["tk_loop"], v["tk_loop"]); continue
    g = abs(u["obj1"] - u["obj0"]); d = (v["obj1"] - u["obj1"]) * u.get("sense", 1)
    print(f"  {a} {p:28} {u['obj0']:.6g} → {u['obj1']:.6g} / {v['obj1']:.6g} ({d / g if g > 1e-9 else float('nan'):+.3f}) 秒 {u['t_loop']} → {v['t_loop']} 回 {u['rounds']} → {v['rounds']} 新 {r['newcuts']} 分離 {r['sepsecs']}s 止 {r['stopped']} 500越 {r['over500']}/{r['calls']}")
for r in R.values():
    if r["result"]["status"] not in ("optimal", "time_limit"): print("!!", r["p"], r["s"], r["th"], r["a"], r["result"]["status"])
