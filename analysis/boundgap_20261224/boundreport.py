"""(g) 当方の下界の報告の確かめ: 木の行の最後の lb・木の行の最大の lb と、結果の bound を比べる。
python3 boundreport.py <結果.jsonl> <ログの場所> <札>
ログの lb は前処理後の目的 (定数を含まない) なので、差が大きい時は解の行の差 (ub と objective) から定数を見積もって直す。"""
import json, sys, re, math, os
from logparse import _open, _o
res, logs, tag = sys.argv[1:4]
print("| 問題 | 木の行 | 最後の lb | 最大の lb | 結果の bound | bound − 最後 | bound − 最大 | 暫定解 |\n|---|---|---|---|---|---|---|---|")
for l in open(res):
    r = json.loads(l)
    if r["solver"] != "ours": continue
    n = r["problem"]; p = f"{logs}/{tag}_{n}_ours.log.gz"
    if not os.path.exists(p): continue
    pts = [(float(m[1]), int(m[2]), float(m[4]), float(m[5])) for m in map(_o.match, _open(p)) if m]
    b, o = r["result"].get("bound"), r["result"].get("objective")
    b = float(b) if b is not None else math.nan; o = float(o) if o is not None else math.nan
    pts = [x for x in pts if math.isfinite(x[2])]
    if not pts: print(f"| {n} | 0 | - | - | {b:.8g} | - | - | {o:.8g} |"); continue
    ub = pts[-1][3]; off = 0.0
    if math.isfinite(ub) and math.isfinite(o) and abs(ub - o) > 1e-4 * max(1, abs(o)):
        off = o - ub
    a, mx = pts[-1][2] + off, max(x[2] for x in pts) + off
    print(f"| {n} | {len(pts)} | {a:.8g} | {mx:.8g} | {b:.8g} | {b-a:.3g} | {b-mx:.3g} | {o:.8g}{' (定数 %.6g)' % off if off else ''} |")
