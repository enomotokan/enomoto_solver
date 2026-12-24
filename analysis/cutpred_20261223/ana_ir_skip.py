"""命令数の比べ (clock と skip1、ana_ir.py の写し)。python3 ana_ir_skip.py res_ir_skip.jsonl > ana_ir_skip.md"""
import json, math, sys
d = {}
for r in map(json.loads, open(sys.argv[1])): d.setdefault(r["problem"], {})[r["tag"]] = r
print("| 問題 | 終わり方 | ノード clock → skip1 | LP の回 | LP の反復 | 反復 / LP | 検査の回 | 命令数の比 | 命令数/反復の比 | 命令数/LP の比 | 命令数/ノードの比 |\n|---|---|---|---|---|---|---|---|---|---|---|")
L = {k: [] for k in ("ir", "it", "lp", "nd")}
for p, a in d.items():
    if len(a) < 2 or not all(x["ir"] and x["dyncount"] for x in a.values()): print(f"| {p} | 欠け |"); continue
    x, y = a["clock"], a["skip1"]; X, Y = x["dyncount"], y["dyncount"]; nx, ny = x["result"]["nodes"], y["result"]["nodes"]
    q = y["ir"] / x["ir"]; li = Y["lp_iters"] / X["lp_iters"]; ls = Y["lp_solves"] / X["lp_solves"]; nd = max(ny, 1) / max(nx, 1)
    for k, v in zip(L, (q, q / li, q / ls, q / nd)): L[k].append(v)
    print(f"| {p} | {x['result']['status']}/{y['result']['status']} | {nx} → {ny} | {X['lp_solves']} → {Y['lp_solves']} | {X['lp_iters']} → {Y['lp_iters']} | {X['lp_iters']/X['lp_solves']:.2f} → {Y['lp_iters']/Y['lp_solves']:.2f} | {X['cut_eval']} → {Y['cut_eval']} | {q:.3f} | {q/li:.3f} | {q/ls:.3f} | {q/nd:.3f} |")
g = lambda v: math.exp(sum(map(math.log, v)) / len(v))
print(f"| **相乗平均 ({len(L['ir'])} 問)** | | | | | | | {g(L['ir']):.3f} | {g(L['it']):.3f} | {g(L['lp']):.3f} | {g(L['nd']):.3f} |")
