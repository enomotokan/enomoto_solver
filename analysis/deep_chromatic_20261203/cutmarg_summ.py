"""res_cutmarg.jsonl のまとめ (cutmarg_summ.txt)。問題 × 腕ごとに、カットの回りの数 (最後の `cut round N:` の N + 1)、CUTMARG で止まったか、
カットのループの終わりの時刻 (最後の回りの行の時刻)、根の下界 (`cut loop done` の右の値)、結果 (最適の秒 / 未了は 60 + 相対ギャップ)。
解く時間は、最適で終えたら秒、終えなければ 60 × (1 + 相対ギャップ) (ギャップが無限なら 120) とし、腕ごとに幾何平均を出す。
"""
import json
import math
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = [json.loads(l) for l in (HERE / (sys.argv[1] if len(sys.argv) > 1 else "res_cutmarg.jsonl")).read_text().splitlines() if l.strip()]
by = {}
for r in R:
    by[(r["problem"], r["threads"], r["seed"], r["arm"])] = r
arms = []
for r in R:
    if r["arm"] not in arms:
        arms.append(r["arm"])


def info(r):
    rounds, t_end, rb, stop = 0, None, None, False
    for l in r["log"]:
        m = re.search(r"cut round (\d+): \d+ cuts .*\(([0-9.]+)s\)$", l)
        if m:
            rounds = max(rounds, int(m.group(1)) + 1)
            t_end = float(m.group(2))
        if "CUTMARG" in l and "-> stop" in l:
            stop = True
        m = re.search(r"cut loop done: .* -> (\S+)$", l)
        if m:
            rb = float(m.group(1))
    x = r["result"]
    if x is None:
        sc = 2 * r["tl"]
    elif x["status"] == "optimal":
        sc = x["time"]
    else:
        o, b = x["objective"], x["bound"]
        g = abs(o - b) / max(abs(o), 1e-9) if o is not None and b is not None and math.isfinite(b) else 1.0
        sc = r["tl"] * (1 + min(g, 1.0))
    return rounds, stop, t_end, rb, sc


keys = sorted({(r["problem"], r["threads"], r["seed"]) for r in R})
print(f"{len(R)} 回。列: 回り数 (CUTMARG で止まれば *) / ループの終わりの秒 / 根の下界 / 解く時間 (未了は 60 × (1 + ギャップ))")
geo = {a: [] for a in arms}
for k in keys:
    cells = []
    for a in arms:
        r = by.get(k + (a,))
        if r is None:
            cells.append(f"{'-':>34s}")
            continue
        n, st, te, rb, sc = info(r)
        geo[a].append(sc)
        cells.append(f"{n:2d}{'*' if st else ' '} {te if te is not None else float('nan'):7.1f}s {rb if rb is not None else float('nan'):12.5g} {sc:7.1f}")
    print(f"{k[0]:24s} {k[1]}T s{k[2]} | " + " | ".join(cells))
print()
for a in arms:
    v = geo[a]
    print(f"{a:10s} 幾何平均 {statistics.geometric_mean(v):7.2f} 秒 ({len(v)} 問、最適 {sum(1 for x in v if x < 60)} 問)")
