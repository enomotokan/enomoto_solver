"""shadow.jsonl・shadow2.jsonl の表。埋めた割合 = (足した後 − ループの終わり) ÷ (刈りの上限 − ループの終わり)。python3 tab.py"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent; R = [json.loads(l) for l in open(D / "shadow2.jsonl")]; best = {}
print("| 問題 | 種 | 腕 | 第2段 | ループの終わり | 足した後 | 埋めた割合 | 木の下界 (100 ノード) | 回 | 足した本数 | LP の反復 (足した分 / 最初から) | 根の段の秒 | 足した LP の秒 | 備考 |\n|" + "---|" * 14)
for r in R:
    q = r.get("seq")
    if not q: print(f"| {r['p']} | {r['s']} | {r['arm']} | | {r.get('root')} | - | | | | | | | | {r.get('note')} |"); continue
    off = r['root'] - q[0][0]  # 書き出した LP の目的値には前処理の定数項が入っていない
    z0, z1 = q[0][0] + off, q[-1][0] + off; g = (z1 - z0) / max(1e-9, (r["cutoff"] or 1e30) - z0)
    print(f"| {r['p']} | {r['s']} | {r['arm']} | {'○' if r.get('ph2') else ''} | {z0:.6g} | {z1:.6g} | {g:.3f} | {r['tree_lb']:.6g}{' ◎' if z1 > r['tree_lb'] + 1e-6 * abs(z1) else ''} | {len(q) - 1} | {r['added']} | {sum(a[2] for a in q[1:])} / {q[0][2]} | {r['root_sec']} | {sum(a[3] for a in q[1:]):.2f} | {r.get('note', '')} |")
print("\n| 問題 | 時点 (根の段の倍) | ループの終わり | プール全部 | 木の下界 | 差 ÷ (刈りの上限 − 木の下界) |\n|---|---|---|---|---|---|")
for l in open(D / "shadow.jsonl"):
    r = json.loads(l)
    if not isinstance(r.get("pool_lp"), float) or not r.get("cutoff") or r.get("tree_lb") is None: print(f"| {r['p']} | {r.get('k', '-')} | {r.get('loop_root')} | {r.get('pool_lp', r.get('note'))} | | |"); continue
    print(f"| {r['p']} | {r['k']} | {r['loop_root']:.6g} | {r['pool_lp']:.6g} | {r['tree_lb']:.6g} | {(r['pool_lp'] - r['tree_lb']) / max(1e-9, r['cutoff'] - r['tree_lb']):+.3f} |")
