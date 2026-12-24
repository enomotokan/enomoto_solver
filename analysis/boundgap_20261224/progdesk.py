"""値なしの延長 (「進」: 直近 5 ラウンドに相対 1e-4 を超える伸びがあれば続ける) を 0.5 の走のログで机上に見る。
python3 progdesk.py <ログの場所> <res.jsonl...>
始まり = 0.1 の腕が上限で止まったラウンド数、終わり = 0.5 の腕の終わり。300 秒の走だけ。値はループの秒とカットの後の LP の値。"""
import json, sys
from pathlib import Path
from balance_lib import rd, prog
K = {}
for f in sys.argv[2:]:
    for l in open(f):
        r = json.loads(l)
        if r["tl"] == 300: K.setdefault((r["problem"], r["seed"]), set()).add(r["tag"][-1])
d = Path(sys.argv[1]); print("| 問題 | 種 | 0.1 で止まる (ラウンド・秒・値) | 「進」 | 0.5 の終わり | 0.5 の伸びのうち「進」で取れる割合 | 使う秒の割合 |\n|---|---|---|---|---|---|---|")
for (p, s), t in sorted(K.items()):
    if len(t) < 2: continue
    q = "" if s == 1 else f"_s{s}"; _, cd = rd(d / f"tf_d_{p}_ours{q}.log.gz"); P, c = rd(d / f"tf_h_{p}_ours{q}.log.gz")
    if not cd or not c or not P: print(f"| {p} | {s} | ログなし | | | | |"); continue
    i0 = next((i for i, x in enumerate(P) if x[0] >= cd["rounds"] - 1), len(P) - 1); i = i0
    while i < len(P) - 1 and prog(P, i): i += 1
    z = P[0][4]; F = lambda i: f"{P[i][0]}・{P[i][4] - z:.0f}・{P[i][1]:.7g}"; G = P[-1][1] - P[i0][1]; W = P[-1][4] - P[i0][4]
    small = G <= 1e-4 * max(1, abs(P[-1][1]))
    print(f"| {p} | {s} | {F(i0)} | {F(i)} | {F(-1)} ({c['reason']}) | {'伸びなし' if small else f'{(P[i][1] - P[i0][1]) / G:.0%}'} | {f'{(P[i][4] - P[i0][4]) / W:.0%}' if W > 1 else '-'} |")
