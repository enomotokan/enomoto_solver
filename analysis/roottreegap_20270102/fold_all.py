"""畳み (fold.py と同じ決まり) を公開ログの全部の問題で数える: python3 fold_all.py <ログの所> → fold_all.txt。窓ごとに「その節の範囲を過ぎるまで木が続き、手前で開いた節が 20 以上あった問題」のうち畳みがあった問題。窓の外の同じ幅 (比) も並べる。"""
import re, sys
from pathlib import Path
import ts
from common import *
B_, cur = {}, None
for l in open(next(Path(sys.argv[1]).glob("*copt.*.out")), errors="replace"):
    if m := re.match(r"@01 modified/p_(.+)\.mps", l): cur = m[1]; B_[cur] = []
    elif cur: B_[cur].append(l.rstrip("\n"))
out = [f"公開ログの問題 {len(B_)}"]; W = [(150, 180), (200, 300), (300, 400), (400, 500), (500, 600), (600, 700), (700, 800), (800, 1000), (1000, 2000), (2000, 3000), (3000, 4000), (4000, 5000), (5000, 7000), (10000, 20000), (20000, 30000), (30000, 40000), (40000, 50000)]; C_ = {w: [0, 0, []] for w in W}
for p, T in B_.items():
    R = [r for r in ts.copt(T) if r[1] > 0]
    if not R: continue
    N = R[-1][1]
    for w in W:
        pre = [r for r in R if r[1] <= w[0]]
        if N <= w[1] or not pre or pre[-1][2] < 20 or pre[-1][1] < w[0] * .9: continue
        C_[w][0] += 1; hit = False
        for a, b in zip(R, R[1:]):
            if w[0] <= a[1] < w[1] and b[1] <= w[1] and a[2] >= 20 and b[2] <= (0.5 if "E" in b[5] else 0.35) * a[2]: hit = True
        if hit: C_[w][1] += 1
for w, (n, k, _) in C_.items(): out.append(f"節 {w[0]:>6}–{w[1]:<6} 対象 {n:>3} 問、畳み {k:>3} ({100 * k / max(n, 1):.0f}%)")
(D / "fold_all.txt").write_text("\n".join(out) + "\n"); print("\n".join(out))
# 畳みの前後で、残りの隙間 (最後の解 − 下界) の何 % が 1 行 (100 節) で閉じるか。500–600 に畳みのある問題とない問題で
import statistics as st
OPTF = {}; G = {True: {}, False: {}}; SEC = []; st_ = [(300, 400), (400, 500), (500, 600), (600, 700), (700, 800), (800, 900)]
for p, T in B_.items():
    R = [r for r in ts.copt(T) if r[3] is not None]; tr = [r for r in R if r[1] > 0]
    if not tr or tr[-1][1] <= 1000 or tr[-1][4] is None: continue
    z = tr[-1][4]; at = lambda n: next((r for r in reversed(tr) if r[1] <= n), tr[0])
    if at(500)[2] < 20 or z - at(300)[3] <= 1e-6 * max(1, abs(z)): continue
    hit = any(500 <= a[1] < 600 and b[1] <= 600 and b[2] <= (0.5 if "E" in b[5] else 0.35) * a[2] for a, b in zip(tr, tr[1:]))
    for w in st_: a, b = at(w[0])[3], at(w[1])[3]; G[hit].setdefault(w, []).append(100 * (b - a) / max(z - a, 1e-12))
    if hit: SEC.append((at(600)[0] - at(500)[0]) / max(at(500)[0], .01))
o2 = ["", "残りの隙間が 100 節で閉じる % (平均 / 中央値 / 1% 以上閉じた問題の割合)。木が 1000 節を超え、500 節で開いた節が 20 以上の問題"]
for h in (True, False):
    for w in st_:
        v = G[h].get(w, [])
        if v: o2.append(f"{'畳みあり' if h else '畳みなし'} 節 {w[0]}–{w[1]}: n {len(v)}、{st.mean(v):.2f} / {st.median(v):.2f} / {100 * sum(x >= 1 for x in v) / len(v):.0f}%")
o2.append(f"畳みの区間の秒 ÷ そこまでの全部の秒: 中央値 {st.median(SEC):.2f}、四分位 {st.quantiles(SEC, n=4)[0]:.2f}〜{st.quantiles(SEC, n=4)[2]:.2f}")
open(D / "fold_all.txt", "a").write("\n".join(o2) + "\n"); print("\n".join(o2))
