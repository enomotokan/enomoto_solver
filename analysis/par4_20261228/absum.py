"""ab.py のまとめ: python3 absum.py <jsonl> → 問題 × 並びごとに A・B の秒 (回の幾何平均) と比、並びごと・全体の幾何平均"""
import json, math, sys, collections
g = lambda v: math.exp(sum(math.log(max(x, 1e-3)) for x in v) / len(v))
D = collections.defaultdict(lambda: {"A": [], "B": []})
for r in map(json.loads, open(sys.argv[1])): D[(r["p"], r["q"], r["sd"])][r["arm"]].append(r)
G = collections.defaultdict(list)
for (p, q, s), d in sorted(D.items()):
    if not (d["A"] and d["B"]): continue
    a, b = (g([r["t"] + 1 for r in d[x]]) for x in "AB"); G[q].append(b / a); G["全"].append(b / a)
    pa, pb = (g([r["prb"] for r in d[x]]) for x in "AB"); st = ["/".join(sorted({r["st"] for r in d[x]})) for x in "AB"]
    zs = [r["z"] for x in "AB" for r in d[x] if r["st"] == "optimal"]
    print(f"{p[:28]:28} q{q} s{s} {a-1:7.1f} → {b-1:7.1f} 比 {b/a:.3f} | 探り {pa:6.2f} → {pb:6.2f} | 1 回目の固定ほか {'同じ' if d['A'][0]['first'] == d['B'][0]['first'] else str(d['A'][0]['first']) + ' → ' + str(d['B'][0]['first'])} | {st[0]} {st[1]}{' 値が違う' if zs and max(zs) - min(zs) > 1e-6 * max(1, abs(zs[0])) else ''}")
for q, v in G.items(): print(f"並び {q}: {len(v)} 組、秒 + 1 の比の幾何平均 {g(v):.3f}")
