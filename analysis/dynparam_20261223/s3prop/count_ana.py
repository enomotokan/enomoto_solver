"""候補 AB の数えの集計: python3 count_ana.py logs/ABcnt_*.log.gz。影の伝播 (src/mip/s3shadow.rs) の段ごと。段の数えはその段で新しく起きた分。"""
import gzip, json, re, sys
from pathlib import Path
F = ["0.3", "0.15", "0.05", "0"]; R = {}
for f in sys.argv[1:]:
    p = re.match(r"[^_]+_(.*)_s\d+(_t\d+)?_ours", Path(f).name).group(1)
    for l in gzip.open(f, "rt", errors="replace"):
        if l.startswith("S3SHADOW {"): R[p] = json.loads(l[9:])
K = [(p, d) for p, d in R.items() if d["0"]["nodes"] or d["0.3"]["nodes"]]
C = [(p, d) for p, d in K if any(d[f]["n_cont"] for f in F[1:])]
print(f"印の行がある問題 {len(R)}、木のノードがある問題 {len(K)}、下限を緩めると連続列が締まる問題 {len(C)}\n")
print("| 問題 | ノード | 段 | 刈り (うち LP も刈った) | 整数列が締まった (うち LP の解を切る) | 連続列だけ | 何もなし | 整数列の締め (固定) | 連続列の締め | 上限切れ | 伝播の手間 ÷ LP の手間 | 刈れたノードの LP の手間の割合 |\n" + "|---" * 12 + "|")
T = {f: {} for f in F}
for p, d in sorted(C, key=lambda e: -sum(e[1][f]["inf"] + e[1][f]["int"] for f in F[1:]) / max(e[1]["0.3"]["nodes"], 1)):
    for f in F:
        a = d[f]; n = max(a["nodes"], 1); w = max(d["lp_work"], 1)
        for k, v in a.items(): T[f][k] = T[f].get(k, 0) + v
        T[f]["lpw"] = T[f].get("lpw", 0) + d["lp_work"]
        print(f"| {p} | {a['nodes']} | {f} | {a['inf']} ({a['inf_lp_pruned']}) | {a['int']} ({a['int_cuts_lp']}) | {a['cont_only']} | {a['none']} | {a['n_int']} ({a['n_fix']}) | {a['n_cont']} | {a['cap']} | {a['work']/w:.3f} | {a['inf_lp_work']/w:.4f} |")
print("\n合計 (連続列が締まる問題だけ)\n")
for f in F:
    a = T[f]
    if a: print(f"- {f}: ノード {a['nodes']}、刈り {a['inf']} ({a['inf']/a['nodes']:.2%}、うち LP も刈った {a['inf_lp_pruned']})、整数列 {a['int']} ({a['int']/a['nodes']:.2%}、うち LP の解を切る {a['int_cuts_lp']})、連続列だけ {a['cont_only']/a['nodes']:.1%}、何もなし {a['none']/a['nodes']:.1%}、伝播の手間 ÷ LP {a['work']/a['lpw']:.3f}、刈れたノードの LP の手間 {a['inf_lp_work']/a['lpw']:.4f}")
