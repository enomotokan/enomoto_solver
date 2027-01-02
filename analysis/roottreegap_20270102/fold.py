"""COPT の公開ログで「木の途中で開いた節が急に減る」所を数える: python3 fold.py → fold.md。
畳み = 木の中で、開いた節が前の行 (20 以上) の半分以下 (空行の後でない行は 35% 以下。見出しと重なると空行が見えないため) になり、その後も木が続く (処理した節の数があと 20 以上増える)。同じ所で解も良くなったかは別の印 (解)。
ログには再スタートとは書いていないので、何をしているかは分からない。前後 = 畳みの前の 200 節と後の 200 節での下界の上がり (点)。"""
import json, statistics as st
from common import *
from shape import z0, pct, T
L = ["| 問題 | 畳みの数 | 起きた節 (開いた節 前→後、次の行までの秒、前後 200 節の上がり 点) |", "|---|---|---|"]; first = []; G = []
for p in B + C:
    R = [r for r in T[p]["copt"] if r[3] is not None and r[1] > 0]; ev = []; N = R[-1][1]
    at = lambda n: pct(p, max((r[3] for r in R if r[1] <= n), default=R[0][3]))
    for i in range(1, len(R)):
        a, b = R[i - 1], R[i]
        if a[2] >= 20 and b[2] <= (0.5 if "E" in b[5] else 0.35) * a[2] and N - b[1] >= 20:
            nx = next((r for r in R[i:] if r[1] > b[1]), b); sol = b[4] is not None and (a[4] is None or b[4] < a[4]); ev.append((a[1], b[1], a[2], b[2], nx[0] - a[0], at(a[1]) - at(a[1] - 200), at(b[1] + 200) - at(a[1]), sol))
    if ev: first.append((ev[0][0], short(p))); G += [(e[5], e[6]) for e in ev[:1]]
    L.append(f"| {short(p)} | {len(ev)} | " + "、".join(f"{e[0]}–{e[1]} ({e[2]}→{e[3]}{' 解' if e[7] else ''}, {e[4]:.1f}s, {e[5]:.1f} → {e[6]:.1f})" for e in ev[:4]) + " |")
v = [f[0] for f in first]; L += ["", f"畳みがある問題 {len(first)} / {len(B + C)}。最初の畳みの節の中央値 {st.median(v):.0f}、範囲 {min(v)}〜{max(v)}。500〜700 節の間に最初の畳みがある問題 {sum(450 <= x <= 720 for x in v)}", f"最初の畳みの前後 200 節の上がり: 後が前より大きい {sum(b > a + .05 for a, b in G)}、小さい {sum(b < a - .05 for a, b in G)}、同じ {sum(abs(a - b) <= .05 for a, b in G)}"]
(D / "fold.md").write_text("\n".join(L) + "\n"); print("\n".join(L))
