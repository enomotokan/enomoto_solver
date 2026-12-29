"""族ごとのカットの行 (根のカットの終わりに残っている行) と、段だけで届いた伸びの割合: python3 famsum.py roots.jsonl  (前だけの腕がカットを足した問題)"""
import collections, json, sys
D = {}
for d in map(json.loads, open(sys.argv[1])): D[d["p"], d["arm"]] = d
A = ("0x", "fx", "fex"); ok = lambda p: all("e" in D.get((p, a), {}) for a in A)
ps = [p for p, a in D if a == "fx" and ok(p) and any(q["added"] for q in D[p, a].get("stages", []))]
f = collections.defaultdict(lambda: [0] * 3); s = collections.defaultdict(lambda: [0.0] * 3)
for p in ps:
    for i, a in enumerate(A):
        t = max(1, sum(D[p, a].get("fam", {}).values()))
        for k, v in D[p, a].get("fam", {}).items(): f[k][i] += v; s[k][i] += v / t / len(ps)
print(f"問題 {len(ps)}\n| 族 | 行の数 今 / 前 / 前と後 | 問題ごとの割合の平均 今 / 前 / 前と後 |\n|---|---|---|")
for k, v in sorted(f.items(), key=lambda t: -s[t[0]][0]): print(f"| {k} | {' / '.join(map(str, v))} | {' / '.join('%.3f' % x for x in s[k])} |")
r = sorted((D[p, "fx"]["stages"][0]["o1"] - n["b"][0]) / (n["e"][0] - n["b"][0]) for p in ps for n in [D[p, "0x"]] if n["e"][0] - n["b"][0] > 1e-4 * max(1, abs(n["b"][0])))
print(f"段だけの伸び / 今の終わりの伸び: {len(r)} 問、中央 {r[len(r) // 2]:.3f}、1 以上 {sum(x >= 1 for x in r)}、0.5 以上 {sum(x >= .5 for x in r)}、0.05 未満 {sum(x < .05 for x in r)}")
n = lambda d: sum(l[1] for l in d.get("loops", [])); m = lambda v: sorted(v)[len(v) // 2]
print("ループの周 (足した問題) 今 / 前 / 前と後: 合計", [sum(n(D[p, a]) for p in ps) for a in A], "中央", [m([n(D[p, a]) for p in ps]) for a in A])
