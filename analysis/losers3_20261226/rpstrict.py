"""分枝の値まで一致したノードだけで、当方と HiGHS の LP 値を比べる: python3 rpstrict.py <HiGHS のログ (HP 行)> <replay.txt> <当方のログ.gz>...
なぞりは列と向きだけで対応を取るので、一般整数の列では分ける値が違いうる (道筋に 1 つでもあれば別の部分問題)。HP 行の値と ER 行の値を、
同じ列・向きの中で最も狭いもの同士で比べる。HiGHS が道筋から落とした分枝が一般整数の列なら、値が分からないので除く。ログを 2 つ以上渡すと、共通のノードでも比べる。"""
import gzip, re, statistics as st, sys
P = re.compile(r"(\d+)([ud])(-?\d+)$")
def tight(ts):
    d = {}
    for x in ts:
        m = P.match(x)
        if m: k = m[1] + m[2]; v = int(m[3]); d[k] = v if k not in d else (max if m[2] == "u" else min)(d[k], v)
    return d
binv = lambda d: all(v == (k[-1] == "u") for k, v in d.items())
H = {}  # LP 値・固定数・段の数が同じ HP 行のうち、道筋が対応するもの
raw = {}
for l in open(sys.argv[1]):
    if l.startswith("HP "):
        t = l.split(); raw.setdefault((t[4], t[8], t[2]), []).append(tight(x for x in t[10:] if x[0] != "#"))
gen = {k[:-1] for r in raw.values() for d in r for k, v in d.items() if v != (k[-1] == "u")}
for l in open(sys.argv[2]):
    t = l.split(); f = {x[:-1] for x in t[7:] if x[0] != "#"}
    c = [d for d in raw.get((t[4], t[5], t[6]), []) if d.keys() <= f]
    if c: H[int(t[0])] = (max(c, key=len), t[1], float(t[4]), int(t[5]))
print("一般整数とみなした列", len(gen), "対応の付いた HP 行", len(H))
def q(v): return [round(x, 2) for x in st.quantiles(v, n=4)] if len(v) > 1 else v
D = []
for fn in sys.argv[3:]:
    n = u = 0; R = {}
    for l in gzip.open(fn, "rt"):
        m = re.search(r" ER (.*)", l)
        if not m: continue
        t = m[1].split(); s = int(t[1])
        if s not in H or t[3] != "br" or H[s][1] != "5": continue
        n += 1
        if float(t[5]) != float(t[5]): u += 1; continue  # LP 値がない (NaN) ノード
        o = tight(x for x in t[12:] if x[0] != "#"); h = H[s][0]
        if all(h.get(k) == v for k, v in o.items() if k[:-1] in gen): R[s] = (float(t[5]), H[s][2], int(t[7]) - H[s][3], sum(k[:-1] in gen for k in o), len(o))
    D.append(R); v = list(R.values())
    print(fn.split("/")[-1], "両者とも分枝", n, "LP 値なし", u, "値も一致", len(v), "うち一般整数の分枝あり", sum(x[3] > 0 for x in v))
    for nm, w in (("全部", v), ("深さ 5 以下", [x for x in v if x[4] <= 5]), ("深さ 6 以上", [x for x in v if x[4] > 5])):
        if len(w) > 1: print("  ", nm, len(w), "LP 差の四分位", q([a[0] - a[1] for a in w]), "平均", round(st.mean(a[0] - a[1] for a in w), 2), "固定数の差", q([a[2] for a in w]))
for i in range(1, len(D)):
    c = D[0].keys() & D[i].keys()
    if len(c) > 1: print("共通", len(c), "| 1 つ目 - HiGHS", q([D[0][s][0] - D[0][s][1] for s in c]), "|", i + 1, "つ目 - HiGHS", q([D[i][s][0] - D[i][s][1] for s in c]), "| 差", q([D[i][s][0] - D[0][s][0] for s in c]))
