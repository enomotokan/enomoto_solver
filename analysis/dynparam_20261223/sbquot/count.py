"""候補 X の数え: res_*.jsonl の dyncount の sbq_* を問題ごとの表にする (時間は見ない)。python3 count.py 札 res_*.jsonl"""
import json, sys
tag = sys.argv[1]; R = {}
for f in sys.argv[2:]:
    for l in open(f):
        r = json.loads(l)
        if r["tag"] == tag and r.get("dyncount"): R[r["problem"]] = r
K = ["sbq_sel", "sbq_node", "sbq_degen", "sbq_start", "sbq_mid", "sbq_half", "sbq_dbl", "sbq_half_thr", "sbq_dbl_thr"]
print("| 問題 | 状態 | 選び | 強分枝した | 退化で省いた | 始めから予算切れ | 途中で予算切れ | 半分なら変わる | 2 倍なら変わる | うちしきい値だけ (半分・2 倍) | 強分枝/ノードの反復 | しきい値の平均 | 1 位と違う | ln 点数の伸びの平均 | 伸び ÷ 反復 1000 |")
print("|" + "---|" * 15)
tot = dict.fromkeys(["start", "mid", "half", "dbl", "node", "sel"], 0); n = 0
for p, r in sorted(R.items(), key=lambda x: -(x[1]["dyncount"]["sbq_dbl"] / max(1, x[1]["dyncount"]["sbq_sel"]))):
    d = r["dyncount"]; s = d["sbq_sel"]
    if not s: continue
    n += 1
    for k in tot: tot[k] += d["sbq_" + k] > 0
    pc = lambda k: f"{d[k]} ({100 * d[k] / s:.0f}%)"
    it, nt, ln = d["sbq_iter"], d["sbq_nodeiter"], d["sbq_ln_e6"] / 1e6
    print(f"| {p} | {r['result'].get('status')} | {s} | {pc('sbq_node')} | {pc('sbq_degen')} | {pc('sbq_start')} | {pc('sbq_mid')} | {pc('sbq_half')} | {pc('sbq_dbl')} | {d['sbq_half_thr']}・{d['sbq_dbl_thr']} | {it}/{nt} = {it / max(1, nt):.2f} | {d['sbq_thr_e3'] / 1e3 / s:.2f} | {d['sbq_chg']}/{d['sbq_node']} | {ln / max(1, d['sbq_top']):.2f} | {1e3 * ln / max(1, it):.2f} |")
print(f"\n分枝の選びがあった問題 {n}、うち 1 回でも: " + "・".join(f"{k} {v}" for k, v in tot.items()))
