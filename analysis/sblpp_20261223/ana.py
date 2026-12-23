#!/usr/bin/env python3
"""sblpp の集計: res_*.jsonl の SBLPP の数えを、根・木 × 選んだ列・選ばなかった候補・分枝せずに終わったノード × 腕 R・P・RP で合計し、
問題ごとの RP の数も出す。  python3 ana.py → ana.md"""
import json, glob
from pathlib import Path
D = Path(__file__).resolve().parent
rows = [json.loads(l) for f in sorted(glob.glob(str(D / "res_*.jsonl"))) for l in open(f)]
rows = [r for r in rows if r.get("sblpp")]
KEYS = ["cands_both", "closed_one", "closed_both", "cands_with_common", "common", "fix01", "general", "new_in_rp", "later_in_chosen", "cuts_lp_x"]
out = ["# sblpp の数え (P58 × 種 1、1T・120 秒、ana.py が書く)", "", f"問題 {len(rows)}。版 {sorted({r['src'] for r in rows})}。", ""]
for where in ["root", "tree"]:
    out += [f"## {where}", "", "| 区分 | 腕 | " + " | ".join(KEYS) + " | 当たった問題 |", "|---|---|" + "---|" * len(KEYS) + "---|"]
    for cls in ["chosen", "other", "unbranched"]:
        for arm in ["R", "P", "RP"]:
            k = f"{where}_{cls}_{arm}"
            s = {x: sum(r["sblpp"][k][x] for r in rows) for x in KEYS}
            hit = sum(1 for r in rows if r["sblpp"][k]["common"] > 0)
            out.append(f"| {cls} | {arm} | " + " | ".join(str(s[x]) for x in KEYS) + f" | {hit} |")
    t = {x: sum(r["sblpp"][f"{where}_{x}"] for r in rows) for x in ["sb_nodes", "acc_tight", "acc_pruned", "acc_in", "lp_ms", "r_ms", "prop_ms", "clone_ms"]}
    out += ["", f"強分枝のノード {t['sb_nodes']}、積み上げ: 元の共通の締め {t['acc_in']} → 伝播の後に締まった列 {t['acc_tight']}、刈れたノード {t['acc_pruned']}。"
            f"手間: 子の LP {t['lp_ms']/1e3:.1f} 秒に対し R {t['r_ms']/1e3:.2f} 秒 ({100*t['r_ms']/max(t['lp_ms'],1e-9):.1f}%)・伝播 {t['prop_ms']/1e3:.2f} 秒 ({100*t['prop_ms']/max(t['lp_ms'],1e-9):.1f}%)・写し {t['clone_ms']/1e3:.2f} 秒 ({100*t['clone_ms']/max(t['lp_ms'],1e-9):.1f}%)。", ""]
# 問題ごと (木、選ばなかった候補 + 分枝せずに終わった、RP)
out += ["## 問題ごと (木、選ばなかった候補 + 分枝せずに終わったノード、RP)", "", "| 問題 | 候補 | 共通の締め | RP で初めて | LP 解を切る | 片側が閉じる | 両側が閉じる | 積み上げで締まる |", "|---|---|---|---|---|---|---|---|"]
per = []
for r in rows:
    s = r["sblpp"]; g = lambda x: s["tree_other_RP"][x] + s["tree_unbranched_RP"][x]
    per.append((g("common"), r["problem"], g("cands_both"), g("new_in_rp"), g("cuts_lp_x"), g("closed_one"), g("closed_both"), s["tree_acc_tight"]))
for c, p, n, nw, cu, c1, c2, acc in sorted(per, reverse=True):
    if c or c1 or c2: out.append(f"| {p} | {n} | {c} | {nw} | {cu} | {c1} | {c2} | {acc} |")
(D / "ana.md").write_text("\n".join(out) + "\n"); print("\n".join(out))
