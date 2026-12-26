"""なぞりのログ (ER 行) の余分なノードが、HiGHS の木のどこの下にあるかを数える: python3 rpana.py <replay.txt> <当方のログ.gz>"""
import collections, gzip, re, statistics as st, sys
H = {}
for l in open(sys.argv[1]):
    t = l.split(); H[frozenset(x[:-1] for x in t[7:] if x[0] != "#")] = (int(t[0]), int(t[1]), float(t[4]), int(t[5]), t[2])
E = []
for l in gzip.open(sys.argv[2], "rt"):
    m = re.search(r" ER (.*)", l)
    if m:
        t = m[1].split(); E.append((int(t[1]), t[3], float(t[5]), int(t[7]), int(t[9]), float(t[10]), int(t[11]), [re.match(r"\d+[ud]", x).group() for x in t[12:] if x[0] != "#"]))
inn = [e for e in E if e[0] >= 0]; print("ノード", len(E), "HiGHS の木にある", len(inn), "/", len(H))
nm = {0: "目的値", 1: "伝播で矛盾", 2: "LP 実行不能", 4: "下界", 5: "分枝"}
print("HiGHS の結果 × 当方の終わり方:", dict(collections.Counter((nm.get(e[4], e[4]), e[1]) for e in inn)))
br = [e for e in inn if e[4] == 5 and e[1] == "br"]
print("両者とも分枝したノードの LP 値の差 (当方 - HiGHS) 中央値・四分位:", [round(x, 3) for x in st.quantiles([e[2] - e[5] for e in br], n=4)], "固定数の差:", st.quantiles([e[3] - e[6] for e in br], n=4))
g = collections.defaultdict(list)
for e in E:
    if e[0] >= 0: continue
    p = e[7]; i = next(i for i in range(len(p), -1, -1) if frozenset(p[:i]) in H); a = H[frozenset(p[:i])]
    g[(nm.get(a[1], a[1]), frozenset(p[:i]), p[i] if a[1] == 5 else "")].append(e)
c = collections.defaultdict(list)
for k, v in g.items(): c[k[0]].append(len(v))
for k, v in c.items():
    print(f"親が HiGHS で「{k}」: 部分木 {len(v)}、ノード {sum(v)}、1 ノードだけの部分木 {sum(x == 1 for x in v)}、大きいほうから {sorted(v)[-8:]}")
