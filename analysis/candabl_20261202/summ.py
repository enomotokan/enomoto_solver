"""candabl の集計: python summ.py [res.jsonl ...] → 標準出力 (README の表の元)。
(問題, スレッド, 種) ごとに 10 設定の時間 (解けない回は上限 600 秒で数え、末尾に t) とノード数を並べ、
部品 X の効き目を 2 通りで出す: 足した効き pX/def と、外した効き cand/mX (どちらも ずらし 10 秒の比、1 より大きければ X が遅くする)。"""
import glob, json, math, sys
from pathlib import Path
from cfg import NAMES, PARTS
D = Path(__file__).resolve().parent
TL, SH = 600.0, 10.0
R = {}
for f in sys.argv[1:] or [str(D / "res.jsonl")]:
    for g in glob.glob(f):
        for l in open(g, encoding="utf-8"):
            if l.strip():
                r = json.loads(l); n, th = r["cfg"].rsplit("_", 1)
                R[(r["problem"], th, r["seed"], n)] = r
def solved(r): return str(r["result"].get("status")) in ("optimal", "infeasible")
def t(r): return min(r["result"].get("time") or TL, TL) if solved(r) else TL
def cell(r):
    if r is None: return "—"
    s = f"{t(r):.0f}" + ("" if solved(r) else "t")
    return s + f" ({r['result'].get('nodes')})"
cases = sorted({k[:3] for k in R}, key=lambda k: min(R[k + (n,)]["at"] for n in NAMES if k + (n,) in R))
print("| 問題 | スレ | 種 | " + " | ".join(NAMES) + " |")
print("|---|---|---:|" + "---:|" * len(NAMES))
for c in cases:
    print(f"| {c[0]} | {c[1]} | {c[2]} | " + " | ".join(cell(R.get(c + (n,))) for n in NAMES) + " |")
print("\n部品ごとの比 (ずらし 10 秒。足した効き pX/def ・ 外した効き cand/mX。1 より大きければ X が遅くする)\n")
print("| 問題 | スレ | 種 | cand/def | " + " | ".join(f"{x}: p/def ・ cand/m" for x in PARTS) + " |")
print("|---|---|---:|---:|" + "---|" * len(PARTS))
def ratio(a, b):
    if a is None or b is None: return "—"
    return f"{(t(a) + SH) / (t(b) + SH):.2f}"
for c in cases:
    g = lambda n: R.get(c + (n,))
    print(f"| {c[0]} | {c[1]} | {c[2]} | {ratio(g('cand'), g('def'))} | " + " | ".join(f"{ratio(g('p' + x), g('def'))} ・ {ratio(g('cand'), g('m' + x))}" for x in PARTS) + " |")
# 誤答の確かめ: 同じ問題で最適の値が食い違う回
bad = []
for p in sorted({k[0] for k in R}):
    v = {k: r["result"].get("objective") for k, r in R.items() if k[0] == p and r["result"].get("status") == "optimal"}
    vals = [x for x in v.values() if isinstance(x, (int, float))]
    if vals and max(vals) - min(vals) > 1e-6 * max(1.0, abs(max(vals))): bad.append((p, sorted(set(round(x, 6) for x in vals))))
print("\n最適値の食い違い:", bad or "なし")
