"""6 版目の確かめの集計: python analysis/det1t_20261208/summ5.py res6_s0.jsonl ... → 標準出力
腕の組ごと ((new, old) は 1T・4T、(new, nolin) は 4T) に、種ごとと種をまとめて: 解けた数、(秒 + 1) の幾何平均の比 new / 相手 と
95% 区間 (問題ごとの比の対数の t 区間。未解決は上限として入れる)、1.25 倍を越えて違う回、誤答 (optimal どうしの目的値の食い違い)。"""
import json, math, statistics, sys
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        if l.strip():
            r = json.loads(l); a, th = r["cfg"].split("_"); R[(r["problem"], th, a, r["seed"])] = r
DONE = ("optimal", "infeasible")
def tm(r):
    x = r["result"]; return (x["time"] if x["status"] in DONE else r["tl"]) + 1.0
def tq(n):
    return {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571}.get(n, 2.0 if n < 60 else 1.98)
for th, other in (("t1", "old"), ("t4", "old"), ("t4", "nolin")):
    for seeds in ([1], [2], [1, 2]):
        v = []; sol = [0, 0]; far = []
        for (p, t, a, s), r in sorted(R.items()):
            if t != th or a != "new" or s not in seeds or (p, t, other, s) not in R:
                continue
            o = R[(p, t, other, s)]
            q = tm(r) / tm(o); v.append(math.log(q))
            sol[0] += r["result"]["status"] in DONE; sol[1] += o["result"]["status"] in DONE
            if q > 1.25 or q < 0.8:
                far.append(f"{p}/s{s} new {r['result']['status'][:4]} {tm(r)-1:.1f} / {other} {o['result']['status'][:4]} {tm(o)-1:.1f}")
        if not v:
            continue
        n = len(v); m = sum(v) / n; h = tq(n - 1) * statistics.stdev(v) / math.sqrt(n) if n > 1 else float("nan")
        print(f"{th} new/{other} 種 {seeds}: 組 {n}、解けた new {sol[0]} {other} {sol[1]}、(秒+1) の比 {math.exp(m):.3f} [{math.exp(m-h):.3f}, {math.exp(m+h):.3f}]")
        if seeds == [1, 2]:
            for x in far:
                print("    ", x)
bad = [(p, t, a, s, a2, s2) for (p, t, a, s), r in R.items() for (p2, t2, a2, s2), r2 in R.items()
       if p2 == p and r["result"]["status"] == r2["result"]["status"] == "optimal"
       and abs(r["result"]["objective"] - r2["result"]["objective"]) > 1e-6 * max(1, abs(r["result"]["objective"]))]
print("誤答 (組):", len(bad), bad[:5])
