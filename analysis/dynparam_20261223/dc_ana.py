#!/usr/bin/env python3
"""段 2 (a): P58 × 種 1 × 1T・300 秒の ENOMOTO_MIP_DYNCOUNT=1 の数え (res_dc_*.jsonl) の集計 → dc.md
各値について、当たった問題の数と、割合の高い問題を並べる。"""
import json, glob
from pathlib import Path
D = Path(__file__).resolve().parent
rows = [json.loads(l) for f in sorted(glob.glob(str(D / "res_dc_*.jsonl"))) for l in open(f)]
rows = [r for r in rows if r.get("dyncount")]
# (見出し, 分子, 分母, 担当)
Q = [("木の分離: 効いた割合が閾値未満で分離しない ÷ 判定 (TREE_SEP_RATE)", ["tsep_skip"], ["tsep_pass", "tsep_probe", "tsep_skip"], "C HsTC"),
     ("木の分離: 時間の予算で止めた ÷ 判定 (TREE_SEP_TIME_FRAC・LP_FRAC)", ["tsep_budget_stop"], ["tsep_pass", "tsep_probe", "tsep_skip"], "C HsTC"),
     ("強分枝: MAXCAND で止めた ÷ 強分枝のノード", ["sb_stop_maxcand"], ["sb_stop_maxcand", "sb_stop_lookahead", "sb_stop_budget", "sb_stop_other"], "D Ewwj"),
     ("強分枝: LOOKAHEAD で止めた ÷ 強分枝のノード", ["sb_stop_lookahead"], ["sb_stop_maxcand", "sb_stop_lookahead", "sb_stop_budget", "sb_stop_other"], "D Ewwj"),
     ("強分枝: 予算 (SB_QUOT) で止めた ÷ 強分枝のノード", ["sb_stop_budget"], ["sb_stop_maxcand", "sb_stop_lookahead", "sb_stop_budget", "sb_stop_other"], "D Ewwj"),
     ("強分枝の子の LP: 反復の上限で止まった ÷ 子 (SB_ITERMULT)", ["sb_child_iterlim"], ["sb_child"], "H FinV"),
     ("衝突解析: 手間の割合で休んだ ÷ 呼び出し (CONFLICT_TIME_FRAC)", ["conf_rest"], ["conf_rest", "conf_run"], "B HwBw"),
     ("ノードの LP: 手間の上限で止まった ÷ ノードの LP", ["nodelp_cap"], ["nodelp"], "(LP)"),
     ("根のカット: 候補が本数の上限を超えたラウンド ÷ ラウンド (ROOT_MAX_CUTS)", ["rootcut_over_max"], ["rootcut_round"], "F FVbj")]
out = ["# 段 2 (a) DYNCOUNT の数え (P58 × 種 1、1T・300 秒、dc_ana.py が書く)", "",
       f"問題 {len(rows)}。版は {sorted({r['src'] for r in rows})}。強分枝のノード = 信頼できる候補に来て止めた以外の止まり方の合計 (強分枝をしたノード)。", "",
       "| 値 (担当) | 当たった問題 | 割合の高い問題 (割合、分子/分母) |", "|---|---|---|"]
for h, num, den, who in Q:
    v = []
    for r in rows:
        c = r["dyncount"]; n = sum(c[k] for k in num); d = sum(c[k] for k in den)
        if d > 0: v.append((n / d, n, d, r["problem"]))
    hit = [x for x in v if x[1] > 0]
    top = ", ".join(f"{p} {a:.2f} ({n}/{d})" for a, n, d, p in sorted(hit, reverse=True)[:8])
    out.append(f"| {h} ({who}) | {len(hit)}/{len(v)} | {top or '-'} |")
(D / "dc.md").write_text("\n".join(out) + "\n"); print("\n".join(out))
