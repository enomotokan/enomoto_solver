"""symfix の結果の表: python analysis/slow_coll_20261219/symfix/summ.py [res_s0.jsonl ...]
(問題, スレッド数) ごとに既定と ab の状態・秒・暫定解・下界を並べ、解けた数と 10 秒ずらしの幾何平均 (時間切れは上限の 2 倍) を出す。"""
import json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
ARM = __import__("os").environ.get("ARM", "ab")  # 比べる腕の名 (SYM_UNION の比べは ARM=un)
fs = sys.argv[1:] or [str(D / f"res_s{k}.jsonl") for k in range(4)]


def f(x, st):
    if st == "optimal": return f"最適 {x['time']:.1f}"
    o = x.get("objective"); b = x.get("bound")
    return f"{st} (暫定 {o if o is None else round(o, 4)}, 下界 {b if b is None else round(b, 4)})"


for fn in fs:
    R = {}
    for l in open(fn):
        r = json.loads(l); R[(r["problem"], r["cfg"][-2:], r["cfg"][:-3])] = (r["result"], r["limit"] if "limit" in r else None)
    keys = sorted({(p, t) for p, t, _ in R}, key=lambda k: (k[1], list(R).index((k[0], k[1], "def"))))
    print(f"### {Path(fn).name}\n\n| 問題 | T | 既定 | {ARM} |\n|---|---|---|---|")
    agg = {}
    for p, t in keys:
        d, a = R[(p, t, "def")][0], R[(p, t, ARM)][0]
        print(f"| {p} | {t} | {f(d, d['status'])} | {f(a, a['status'])} |")
        g = agg.setdefault(t, [0, 0, [], 0])
        lim = max(d["time"], a["time"]) if not (d["status"] == "optimal" and a["status"] == "optimal") else 0
        lim = 600 if lim > 400 else 300
        td = d["time"] if d["status"] == "optimal" else 2 * lim; ta = a["time"] if a["status"] == "optimal" else 2 * lim
        g[0] += d["status"] == "optimal"; g[1] += a["status"] == "optimal"; g[2].append(math.log((ta + 10) / (td + 10))); g[3] += 1
    for t, g in agg.items():
        print(f"\n{t}: {g[3]} 問、解けた数 既定 {g[0]} / {ARM} {g[1]}、時間の比 {ARM}/既定 (10 秒ずらしの幾何平均) {math.exp(sum(g[2]) / len(g[2])):.3f}")
    print()
