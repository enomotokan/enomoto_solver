"""genmemo_ab.py の出力の集計: 切 (0) と入 (1) の CPU 秒の中央値、組ごとの比の幾何平均と幅、道筋の一致"""
import json, sys, collections, math, statistics as st
D = collections.defaultdict(dict)
for l in open(sys.argv[1]):
    j = json.loads(l); D[j["p"]][j["k"], j["v"]] = j
G = []
print("| 問題 | 回 | 切 (中央値) | 入 (中央値) | 比 | 比の幅 | 道筋 |\n|---|---|---|---|---|---|---|")
for p, d in D.items():
    ks = [k for k, v in d if v == "0" and (k, "1") in d]
    if not ks: continue
    a = [d[k, "0"]["user"] for k in ks]; b = [d[k, "1"]["user"] for k in ks]; r = [y / x for x, y in zip(a, b)]
    g = math.exp(st.mean(map(math.log, r))); G.append(g)
    same = len({(d[k, v]["nodes"], d[k, v]["obj"], d[k, v]["bound"], d[k, v]["status"]) for k in ks for v in "01"}) == 1
    print(f"| {p} | {len(ks)} | {st.median(a):.2f} | {st.median(b):.2f} | {g:.3f} | {min(r):.3f}〜{max(r):.3f} | {'同じ' if same else '違う'} |")
print(f"幾何平均 {math.exp(st.mean(map(math.log, G))):.3f} ({len(G)} 問)")
