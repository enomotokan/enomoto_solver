"""python3 absum.py ab.jsonl: 組ごとの比 (入 ÷ 既定、秒に 0.1 を足した幾何平均)、問題 × スレッドごと"""
import json, math, sys, collections
R = {tuple(json.loads(l)["key"]): json.loads(l) for l in open(sys.argv[1])}; G = collections.defaultdict(list)
for (p, s, t, a), r in R.items():
    if a == "on" and (p, s, t, "def") in R: G[p.split("__")[0], t].append((math.log((r["time"] + .1) / (R[p, s, t, "def"]["time"] + .1)), r, R[p, s, t, "def"]))
for k, v in sorted(G.items()):
    x = [a for a, _, _ in v]; m = sum(x) / len(x); sd = (sum((a - m) ** 2 for a in x) / (len(x) - 1)) ** .5; h = 2.306 * sd / len(x) ** .5
    sm = sum(r["nodes"] == d["nodes"] for _, r, d in v); f = lambda i: sum(z[i]["status"] == "optimal" for z in v)
    bad = sum(abs(r["obj"] - d["obj"]) > 1e-6 * abs(d["obj"]) for _, r, d in v if r["status"] == d["status"] == "optimal")
    print(f"{k[0]} {k[1]}T: {len(v)} 組 比 {math.exp(m):.3f} [{math.exp(m-h):.3f}, {math.exp(m+h):.3f}]、解けた {f(2)}→{f(1)}、ノード同じ {sm}、食い違い {bad}、平均 {sum(d['time'] for _,_,d in v)/len(v):.1f}→{sum(r['time'] for _,r,_ in v)/len(v):.1f} 秒")
