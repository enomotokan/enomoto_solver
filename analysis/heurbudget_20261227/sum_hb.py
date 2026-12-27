"""上限を外した腕 (wcvb など) を同じ問題の既定 (def) と比べる: (秒+10) の比の幾何平均と、目的値・下界の差。python3 sum_hb.py 結果.jsonl"""
import json, sys, math
D = {}
for l in open(sys.argv[1]):
    d = json.loads(l); D.setdefault((d["problem"], d["seed"]), {}).setdefault(d["tag"], []).append(d["result"])
arms = sorted({t for v in D.values() for t in v} - {"def"}); f = lambda x: "-" if x is None else f"{x:.6g}"
for a in arms:
    print("##", a); G = {}
    for p in sorted(D):
        if a not in D[p] or "def" not in D[p]: continue
        o, n = D[p]["def"][0], D[p][a][0]; r = (n["time"] + 10) / (o["time"] + 10)
        q = (p[0].split("__")[1] if "__" in p[0] else "x1") + f"s{p[1]}"; G.setdefault(q, []).append(r)
        print(f"  {p[0]+" s"+str(p[1]):29} {o['status'][:7]} {o['time']:.1f} {f(o['objective'])}/{f(o['bound'])} n{o['nodes']} -> {n['status'][:7]} {n['time']:.1f} {f(n['objective'])}/{f(n['bound'])} n{n['nodes']}  {r:.3f}{'  目的値が違う' if f(o['objective']) != f(n['objective']) else ''}")
    A = [x for v in G.values() for x in v]; g = lambda v: math.exp(sum(map(math.log, v)) / len(v))
    print("  幾何平均", {k: round(g(v), 3) for k, v in G.items()}, "合計", round(g(A), 3), len(A))
