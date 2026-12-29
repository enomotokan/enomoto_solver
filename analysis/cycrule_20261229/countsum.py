"""count.jsonl の集計: python countsum.py [ファイル]。README 0 節の線 (ア)(イ)(ウ) を木・LCG ごとに当てる"""
import json, sys
R = [json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else "count.jsonl")]
g = [r for r in R if r.get("graph")]; cyc = [r for r in g if r["graph"][-1][2] > 0]; pre = [r for r in R if not r.get("graph") or r["graph"][-1][2] == 0]
print(f"走らせた {len(R)}、主の木に着いた {len(g)}、輪になりうる {len(cyc)}、落ちた {sum(r['status'] == 'none' for r in R)}")
ok = set()
print("| 問題 | 節点/辺 | 側 | 伝播の矛盾 | 輪の矛盾 (今は出ない) | 輪の固定 (今は出ない) | 変更 | 動き直しの手間 | 節の長さ 輪/今 (件) | 線 |\n|---|---|---|---|---|---|---|---|---|---|")
for r in sorted(R, key=lambda r: r["p"]):
    for k in ("tree", "lcg"):
        d = r.get(k)
        if not d or not (d["cyc_conf"] or d["cyc_fix"] or d["rep_changes"]): continue
        w = d["chg_work"] + d["scan_work"]; rep = (d["rep_work"] + d["rescan_work"]) / max(w, 1)
        a = d["cyc_conf_missed"] >= 0.01 * max(d["prop_conf"], 1) and d["cyc_conf_missed"] > 0 or d["cyc_fix_missed"] >= 0.01 * max(d["changes"], 1) and d["cyc_fix_missed"] > 0; b = rep >= 0.05; c = d["cmp_half"] >= 0.01 * max(d["prop_conf"], 1) and d["cmp_half"] > 0
        L = "".join(x for x, y in (("ア", a), ("イ", b), ("ウ", c)) if y)
        if L: ok.add(r["p"])
        G = r["graph"][-1] if r.get("graph") else ("-", "-", 0); n = max(d["cmp_n"], 1)
        print(f"| {r['p']} | {G[0]}/{G[1]} | {'木' if k == 'tree' else 'LCG'} | {d['prop_conf']} | {d['cyc_conf']} ({d['cyc_conf_missed']}) | {d['cyc_fix']} ({d['cyc_fix_missed']}) | {d['changes']} | {100*rep:.1f}% | {d['cmp_cyc_len']/n:.1f}/{d['cmp_clause_len']/n:.1f} ({d['cmp_n']}) | {L or '-'} |")
print(f"見込みあり {len(ok)} 問: {' '.join(sorted(ok))}")
