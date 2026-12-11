"""段 1.5 の集計: DW の根の下界 (dwcg.jsonl・dwcg_agg.jsonl) を、LP 緩和 (lpval.jsonl、highspy)・ENOMOTO の根の下界 (enroot.jsonl、
今の既定、カット後)・既知の最適値 (rel240c の solu.json) と並べる。python analysis/dwscan_20261211/dw/dwsumm.py > dw/summ.txt

閉じたギャップ = (DW − 比べる下界) / (最適値 − 比べる下界)。比べる下界は元の問題の LP 緩和と ENOMOTO の根の下界。
DW の下界は罰金つきの主問題の Lagrange の下界 (どの時点でも正しい下界)。収束しなければ途中の最良。
人工変数が収束後も残る (art > 0) 問題は、DW の緩和が実行不能の見込み (罰金 M が効いて下界が大きくなる)。
"""
import json
from pathlib import Path
HERE = Path(__file__).resolve().parent
A = HERE.parents[1]


def load(f):
    p = HERE / f
    return {json.loads(l)["problem"]: json.loads(l) for l in open(p)} if p.exists() else {}


DW, AG, LP, EN, CK = load("dwcg.jsonl"), load("dwcg_agg.jsonl"), load("lpval.jsonl"), load("enroot.jsonl"), load("dwcg_lpcheck.jsonl")
solu = json.load(open(A / "rel240c_20261204/solu.json"))
P = (HERE / "probs.txt").read_text().split()
TL12 = set(P[:12])


def cg(v, lo, opt):
    if v is None or lo is None or opt is None or abs(opt - lo) < 1e-9:
        return None
    return (v - lo) / (opt - lo)


def f(x, d=4):
    if x is None:
        return "-"
    if isinstance(x, float):
        return f"{x:.{d}g}"
    return str(x)


def dwval(r):
    return r.get("master_z") if r.get("status") in ("converged", "no column") and abs(r.get("art", 0)) <= 1e-6 else r.get("dw_lb")


print("確かめ (価格付けを LP にした DW = 前処理の後の LP 緩和): " + ", ".join(
    f"{p} {'一致' if abs((1e99 if dwval(CK[p]) is None else dwval(CK[p])) - LP.get(p, {}).get('lp_pre', -1e99)) <= 1e-6 * max(1, abs(LP.get(p, {}).get('lp_pre', 1))) else '違う ' + f(CK[p].get('dw_lb')) + ' / ' + f(LP.get(p, {}).get('lp_pre')) + ' ' + CK[p].get('status', CK[p].get('error', ''))}"
    for p in P if p in CK))
print()
print("| 問題 | 時間切れ 12 | 最適値 | LP (元) | ENOMOTO 根 | DW の下界 | 状態 | 閉じたギャップ (LP から) | (ENOMOTO 根から) | 列 | 反復 | 秒 | 集約: 下界 / 列 / 秒 (組) |")
print("|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---|")
rows = []
for p in P:
    d, a, l, e = DW.get(p, {}), AG.get(p, {}), LP.get(p, {}), EN.get(p, {}).get("result", {})
    s = solu.get(p, {})
    opt = s.get("value") if s.get("kind") in ("opt", "best") else None
    lp, root, dw = l.get("lp_orig"), e.get("root_bound"), d.get("dw_lb")
    # 収束 (下界と主問題の値が一致、または足す列がない) で人工変数が 0 なら主問題の値が DW の下界。
    # そうでなければ途中の最良の Lagrange の下界 (非有界のブロックがあると −∞ になる)
    if d.get("status") in ("converged", "no column") and abs(d.get("art", 0)) <= 1e-6 and d.get("master_z") is not None:
        dw = d["master_z"]
    st = d.get("status", d.get("error", "-")[:40] if d else "-")
    if d.get("art", 0) and d.get("art", 0) > 1e-6 and d.get("status") in ("converged", "no column"):
        st += f" (人工 {d['art']:.3g})"
    # 集約した形が収束していれば、それを DW の下界とする (同じ緩和なので値は同じはず、速く収束する)
    if a and a.get("status") in ("converged", "no column") and abs(a.get("art", 0)) <= 1e-6 and d.get("status") == "time":
        dw, st = a["master_z"], st + " → 集約で収束"
    # 未収束で、途中の Lagrange の下界が LP (元) にも届かないものは「測れず」とする (主問題の値は DW の値の上からの見積り)
    unmeasured = d.get("status") == "time" and "集約" not in st and (dw is None or lp is None or dw < lp - 1e-6 * max(1, abs(lp)))
    if unmeasured:
        st += f" (測れず、主問題 {f(d.get('master_z'))})"
        dw = None
    g1, g2 = cg(dw, lp, opt), cg(dw, root, opt)
    agg = "-" if not a else f"{f(a.get('dw_lb'))} / {a.get('columns')} / {a.get('secs')} ({a.get('agg_groups')} 組)"
    print(f"| {p} | {'はい' if p in TL12 else '-'} | {f(opt)} | {f(lp)} | {f(root)} | {f(dw)} | {st} | {'-' if g1 is None else f'{g1:.0%}'} | "
          f"{'-' if g2 is None else f'{g2:.0%}'} | {d.get('columns', '-')} | {d.get('iters', '-')} | {d.get('secs', '-')} | {agg} |")
    rows.append((p, g1, g2, d))
ok = [r for r in rows if r[2] is not None]
print(f"\n測れず (600 秒で未収束、途中の下界が LP 未満): {sum(1 for r in rows if r[2] is None and r[3].get('status') == 'time')} 問: "
      + ", ".join(r[0] for r in rows if r[2] is None and r[3].get('status') == 'time'))
print(f"ENOMOTO の根より DW が強い (閉じたギャップ > 1%): {sum(1 for r in ok if r[2] > 0.01)} / {len(ok)} 問: "
      + ", ".join(f"{r[0]} {r[2]:.0%}" for r in ok if r[2] > 0.01))
print(f"うち時間切れ 12 問: {sum(1 for r in ok if r[2] > 0.01 and r[0] in TL12)} / {sum(1 for r in ok if r[0] in TL12)}")
print(f"ENOMOTO の根より弱い (< −1%): " + ", ".join(f"{r[0]} {r[2]:.0%}" for r in ok if r[2] < -0.01))
