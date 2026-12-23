#!/usr/bin/env python3
"""候補 Y: 木のノードの 1 ラウンドの本数の上限 (NODE_MAX_CUTS 20) に当たる頻度の表。python3 cnt_ana.py res_cnt_*.jsonl
列: ラウンド = 候補が 1 本以上あったラウンド、候補超 = 候補が 20 本を超えた、半分超 = 採った本数が 10 本を超えた (値 10 で判断が変わる)、
縛り = 上限がなければもっと採った (値を上げて判断が変わる)、平均・平均なし = 1 ラウンドに採った本数の平均 (今の上限・上限なし)。"""
import json, sys
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); R[r["problem"]] = r
rows = []; noc = []; bad = []
for p, r in R.items():
    d = r.get("dyncount")
    if d is None: bad.append((p, r["result"].get("status"))); continue
    if not d["nodecut_round"]: noc.append(p); continue
    n = d["nodecut_round"]
    rows.append((d["nodecut_bound"] / n, p, n, d["nodecut_cand_over"], d["nodecut_over_half"], d["nodecut_at_max"], d["nodecut_bound"], d["nodecut_sum"] / n, d["nodecut_sum_nolim"] / n, r["result"].get("status"), r["result"].get("time") or 0))
rows.sort(key=lambda x: (-x[0], -x[4] / x[2]))
print(f"問題 {len(R)}、木のラウンドがある {len(rows)}、ない {len(noc)}、数えの行がない {bad}")
print("| 問題 | ラウンド | 候補超 | 半分超 | 届いた | 縛り | 平均 | 平均なし | 状態 | 秒 |\n|---|---|---|---|---|---|---|---|---|---|")
for _, p, n, co, oh, am, b, a, an, st, t in rows:
    print(f"| {p} | {n} | {co} ({co/n:.2f}) | {oh} ({oh/n:.2f}) | {am} | {b} ({b/n:.2f}) | {a:.1f} | {an:.1f} | {st} | {t:.0f} |")
T = [sum(x[i] for x in rows) for i in range(2, 7)]
print(f"合計: ラウンド {T[0]}、候補超 {T[1]}、半分超 {T[2]}、届いた {T[3]}、縛り {T[4]}")
print(f"縛りが 1 回以上 {sum(x[6] > 0 for x in rows)} 問、1% 以上のラウンド {sum(x[0] >= .01 for x in rows)} 問、10% 以上 {sum(x[0] >= .1 for x in rows)} 問")
print(f"半分超が 1 回以上 {sum(x[4] > 0 for x in rows)} 問、1% 以上のラウンド {sum(x[4] >= .01 * x[2] for x in rows)} 問、10% 以上 {sum(x[4] >= .1 * x[2] for x in rows)} 問")
print("HCM (上限 100) のラウンド / 届いた:", {p: (r["dyncount"]["hcmcut_round"], r["dyncount"]["hcmcut_at_max"]) for p, r in R.items() if r.get("dyncount") and r["dyncount"]["hcmcut_round"]})
print("木のラウンドがない問題:", " ".join(sorted(noc)))
