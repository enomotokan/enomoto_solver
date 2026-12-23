"""候補 W (symcap.md): 前処理の頭の検出 (front、PRELCG summary の front_secs) と行だけの群の検出 (row、ROWSYMH の行) の壁時計の秒を、問題ごとと合計で出す。
既存のログ analysis/noinc_20261222/logs_p58 (P58・1T・300 秒・種 1)。割合は「solve_mip ends ... s」(求解全体) に対するもの。使い方: python3 symcap_secs.py"""
import glob, gzip, re
from pathlib import Path
R = Path(__file__).resolve().parents[2]; T = []
for f in sorted(glob.glob(str(R / "analysis/noinc_20261222/logs_p58/p58_def_*_s1_*"))):
    p = f.split("p58_def_")[1].split("_s1_")[0]; fr = row = tot = 0.0
    for l in gzip.open(f, "rt", errors="replace"):
        if (g := re.search(r"PRELCG summary: .*front_secs ([\d.]+)", l)): fr += float(g[1])
        elif (g := re.search(r"G_row for the heuristic: \d+ generators \(([\d.]+)s", l)): row += float(g[1])
        elif (g := re.search(r"solve_mip ends ([\d.]+)s", l)): tot = float(g[1])
    T.append((fr + row, p, fr, row, tot))
print("| 問題 | front 秒 | row 秒 | 求解の秒 | 割合 |\n|---|---|---|---|---|")
for s, p, a, b, t in sorted(T, reverse=True):
    if s >= 0.05: print(f"| {p} | {a:.2f} | {b:.2f} | {t:.1f} | {100 * s / t if t else 0:.1f}% |")
print(f"\n{len(T)} 問の合計: front {sum(x[2] for x in T):.2f} 秒、row {sum(x[3] for x in T):.2f} 秒、求解 {sum(x[4] for x in T):.0f} 秒。求解の秒の行がない問題: {[x[1] for x in T if not x[4]]}")
print("(時間 + 10) の相乗平均で、両方の秒を引いた比:", end=" ")
import math
V = [x for x in T if x[4]]
print(f"{math.exp(sum(math.log((max(x[4] - x[0], 0) + 10) / (x[4] + 10)) for x in V) / len(V)):.4f}")
