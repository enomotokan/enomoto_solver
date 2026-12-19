"""candabl 10 節の集計: python summ10.py → 標準出力。
(問題, スレッド) ごとに now / B (DEPDROP=0 + PRESOLVE_DEPEQ=1) / B+sym (DEPDROP=0 + PRESOLVE_DEPEQ=y) の 3 種の時間 (解けない回は 600 秒、末尾 t)・ノード数・根の LP 時間を並べ、
ずらし 10 秒の幾何平均比 B/now・By/now と、1 ノードあたりの時間 ((時間 − 根 LP 時間) / ノード数、ノード 0 は除く) を出す。"""
import json, math
from pathlib import Path
D = Path(__file__).resolve().parent
TL, SH = 600.0, 10.0
CF = ["now", "nowB", "nowBy"]
R = {}
for l in open(D / "res10.jsonl", encoding="utf-8"):
    if l.strip():
        r = json.loads(l); n, th = r["cfg"].rsplit("_", 1)
        R[(r["problem"], th, r["seed"], n)] = r
def solved(r): return str(r["result"].get("status")) in ("optimal", "infeasible")
def t(r): return min(r["result"].get("time") or TL, TL) if solved(r) else TL
def cell(r):
    if r is None: return "—"
    x = r["result"]
    return f"{t(r):.0f}{'' if solved(r) else 't'} ({x.get('nodes')}) 根{x.get('root_lp_time') or 0:.1f}"
def pernode(r):
    x = r["result"]; n = x.get("nodes") or 0
    return None if n <= 0 else ((x.get("time") or TL) - (x.get("root_lp_time") or 0)) / n
cases = sorted({k[:3] for k in R}, key=lambda k: min(R[k + (n,)]["at"] for n in CF if k + (n,) in R))
print("| 問題 | スレ | 種 | now | B | B+sym |\n|---|---|---:|---|---|---|")
for c in cases:
    print(f"| {c[0]} | {c[1]} | {c[2]} | " + " | ".join(cell(R.get(c + (n,))) for n in CF) + " |")
print("\n| 問題 | スレ | B/now | By/now | 解けた回 now/B/By | 1 ノード秒 now / B / By |\n|---|---|---:|---:|---|---|")
for p, th in sorted({k[:2] for k in R}, key=lambda k: [c[:2] for c in cases].index(k)):
    sd = sorted({k[2] for k in R if k[:2] == (p, th)})
    def gm(n):
        v = [math.log((t(R[(p, th, s, n)]) + SH) / (t(R[(p, th, s, "now")]) + SH)) for s in sd if (p, th, s, n) in R and (p, th, s, "now") in R]
        return f"{math.exp(sum(v) / len(v)):.2f}" if v else "—"
    ok = "/".join(str(sum(solved(R[(p, th, s, n)]) for s in sd if (p, th, s, n) in R)) for n in CF)
    def pn(n):
        v = [pernode(R[(p, th, s, n)]) for s in sd if (p, th, s, n) in R]
        v = [x for x in v if x is not None]
        return f"{sum(v) / len(v):.3f}" if v else "—"
    print(f"| {p} | {th} | {gm('nowB')} | {gm('nowBy')} | {ok} | {pn('now')} / {pn('nowB')} / {pn('nowBy')} |")
bad = []
for p in sorted({k[0] for k in R}):
    vals = [r["result"].get("objective") for k, r in R.items() if k[0] == p and r["result"].get("status") == "optimal"]
    vals = [x for x in vals if isinstance(x, (int, float))]
    if vals and max(vals) - min(vals) > 1e-6 * max(1.0, abs(max(vals))): bad.append((p, sorted(set(round(x, 6) for x in vals))))
print("\n最適値の食い違い:", bad or "なし")
