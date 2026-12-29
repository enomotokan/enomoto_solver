"""python3 sec_tab.py <sec の出力>: 問題ごとに腕の中央値 (秒・CPU 秒・sys・ページ割り当て・RSS) と、def との秒の比の幾何平均"""
import json, sys, math, statistics as st, collections
g = collections.defaultdict(lambda: collections.defaultdict(list))
for r in map(json.loads, open(sys.argv[1])): g[r["p"]][r["arm"]].append(r)
A = list(dict.fromkeys(a for v in g.values() for a in v)); R = collections.defaultdict(list)
for p, v in g.items():
    md = {a: {k: st.median(x[k] if k != "cpu" else x["user"] + x["sys"] for x in v[a]) for k in ("wall", "cpu", "sys", "flt", "rss")} for a in v}
    if len({(x["status"], x["nodes"], x["obj"]) for a in v for x in v[a]}) > 1: print("道筋違い", p, {(x["status"], x["nodes"]) for a in v for x in v[a]})
    print(f"{p:20}", " | ".join(f"{a} {m['wall']:7.2f} sys {m['sys']:5.2f} flt {m['flt']/1e3:6.0f}k rss {m['rss']:5.0f} 比 {m['wall']/md[A[0]]['wall']:.3f}" for a, m in md.items()))
    for a in md:
        for k in ("wall", "cpu", "rss"): R[a, k].append(math.log(md[a][k] / md[A[0]][k]))
for k, v in R.items(): print(k, round(math.exp(sum(v) / len(v)), 4))
