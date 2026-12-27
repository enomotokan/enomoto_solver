"""中心の手間の上限を「c × zrc × 根の LP の秒」にしたときの机上の数え (HEAD5 12-27、Ei45): python3 budget_scan.py → 標準出力。
前提: 中心の内点法は上限を越えたら途中でやめられ、やめた回の固定は 0 本、手間は上限の秒。上限の中で終わる回は、今の記録と同じ固定と秒。
predict_scan.py と同じく scan240_tip.jsonl と logs_scan の根の LP の秒・zrc を使う (同じ 256 問なので、c の値を選ぶと標本の中での当てはめになる)。"""
import importlib.util, sys
from pathlib import Path
D = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ps", D / "predict_scan.py"); import io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    ps = importlib.util.module_from_spec(spec); spec.loader.exec_module(ps)
rows = ps.rows
W = [x for x in rows if x["fixed"] > 0]; Z = [x for x in rows if x["fixed"] == 0]
need = sorted(((x["sec"] / max((x["zrc"] or 0) * (x["lp_s"] or 0), 1e-9)), x["p"]) for x in W)
print("働く 14 問が上限の中で終わるのに要る c (中心の秒 ÷ (zrc × 根の LP の秒)):"); [print(f"  {p}: {c:.2f}") for c, p in need]
for c in (1, 2, 3, 5, 10):
    keep = [x["p"] for x in W if x["sec"] <= c * (x["zrc"] or 0) * (x["lp_s"] or 0)]
    costZ = sum(min(x["sec"], c * (x["zrc"] or 0) * (x["lp_s"] or 0)) for x in Z)
    mx = max(min(x["sec"], c * (x["zrc"] or 0) * (x["lp_s"] or 0)) for x in Z)
    lostfix = sum(x["fixed"] for x in W if x["p"] not in keep)
    print(f"c = {c}: 働く問題が残る {len(keep)}/14 (落ちる固定 {lostfix} 本: {[x['p'] for x in W if x['p'] not in keep]})、働かない 242 問の中心の秒 {costZ:.0f} (今 {sum(x['sec'] for x in Z):.0f})、最大 {mx:.1f} 秒")
# 根の LP がごく軽い問題 (app1-1 0.05 秒など) で上限が小さくなりすぎるので、上限に下限 F 秒を置いた形も数える
for c, F in ((1, 0.5), (1, 1.0), (1, 2.0)):
    b = lambda x: max(c * (x["zrc"] or 0) * (x["lp_s"] or 0), F)
    keep = [x["p"] for x in W if x["sec"] <= b(x)]
    costZ = sum(min(x["sec"], b(x)) for x in Z)
    print(f"c = {c}、下限 {F} 秒: 働く問題が残る {len(keep)}/14 (落ちる: {[x['p'] for x in W if x['p'] not in keep]})、働かない 242 問の中心の秒 {costZ:.0f}")
