"""数え (DYNCOUNT=pred) のまとめ。python3 ana_pred.py res.jsonl [...]: 固定 8 と予測の形の無駄 (検査 + 遅れ) が LP の秒に占める割合"""
import json, sys
from collections import Counter
rows = [r for f in sys.argv[1:] for r in map(json.loads, open(f)) if r["dyncount"] and r["dyncount"].get("pr_iters")]
tot = Counter()
def line(name, d):
    g = d.get; base = g("pr_iter_ns", 0) + g("p8_ns", 0); pc = lambda x: 100 * x / base
    n8, late8, ns, late = g("p8_ns", 0), g("p8_late_ns", 0), g("ps_ns", 0), g("ps_late_ns", 0)
    pe = lambda a, b: f"{100 * g(a, 0) / g(b, 1):.1f}" if g(b) else "-"
    print(f"| {name} | {g('pr_iters')} | {100*g('pr_true',0)/g('pr_iters'):.0f} | {100*g('pr_inf',0)/g('pr_iters'):.1f} | {g('pr_cross',0)} | {g('p8_n',0)} | {pc(n8):.2f} + {pc(late8):.2f} = {pc(n8+late8):.2f} | "
          f"{g('ps_first',0)}/{g('ps_early',0)}/{g('ps_fb',0)}/{g('ps_hit0',0)}/{g('ps_hitlate',0)}/{g('ps_miss',0)} | {pc(ns):.2f} (初回 {pc(g('ps_first_ns',0)):.2f}) + {pc(late):.2f} = {pc(ns+late):.2f} | {pe('pe_ok_true','pe_n_true')} | {pe('pe_ok_pert','pe_n_pert')} | {pe('pe_low_pert','pe_n_pert')}/{pe('pe_high_pert','pe_n_pert')} |")
print("| 問題 | 対象の反復 | 真の費用 % | −∞ % | 越えた LP | 固定 8 の検査 | 固定 8 の無駄 % (検査 + 遅れ) | 予測: 初回/早すぎ/釣り合い/当たり/遅れ/見落とし | 予測の無駄 % | 推定が一致 % (真) | (摂動) | 摂動で低い/高い % |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|")
for r in sorted(rows, key=lambda r: -r["dyncount"].get("pr_iter_ns", 0)):
    line(r["problem"], r["dyncount"]); tot.update(r["dyncount"])
line("**計**", tot)
