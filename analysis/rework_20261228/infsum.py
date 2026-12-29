"""infscan.py の結果の集計: python3 infsum.py <結果.jsonl>"""
import json, sys
L = [json.loads(l) for l in open(sys.argv[1])]; H = [r for r in L if r["inf"] and r["inf"]["skip"] + r["inf"]["tight"] > 0]
print(f"流した {len(L)} 問、数えの行なし {sum(r['inf'] is None for r in L)}、panic {sum(r['panic'] > 0 for r in L)}、見送り・締めのあった {len(H)} 問、huge だけ {sum(bool(r['inf']) and r['inf']['huge'] > 0 and r['inf']['skip'] + r['inf']['tight'] == 0 for r in L)} 問")
print("\n| 問題 | 状態 | ノード | 見送り | 締め | 列 | 1e6 超 | 1e10 超 | 片側は有限 | 1e15 超で不採用 |\n|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
for r in sorted(H, key=lambda r: -r["inf"]["skip"] - r["inf"]["tight"]):
    i = r["inf"]; print(f"| {r['p']} | {r['status']} | {r['nodes']} | {i['skip']} | {i['tight']} | {i['cols']} | {i['gt1e6']} | {i['gt1e10']} | {i['finite_side']} | {i['huge']} |")
print("\n数えの行がない:", " ".join(f"{r['p']}({r['status']})" for r in L if r["inf"] is None) or "なし")
