"""collen.jsonl の集計: 下限が 1e9 以上 (札が見る) の数と、そのうち組の数が上限 1.5 億以下 (前の形で実際に組み立てて捨てていた = 得がある) の数"""
import json, sys
for f in sys.argv[1:]:
    R = [json.loads(l) for l in open(f)]
    for side, pre in (("そのまま", ""), ("双対化した形", "t_")):
        H = [r for r in R if r[pre + "lb"] >= 1e9]; G = [r for r in H if r[pre + "trip"] <= 1.5e8]
        print(f, side, "全", len(R), "下限 1e9 以上", len(H), "うち組 1.5 億以下", len(G)); [print("   ", r["p"], "最長", r[pre + "k"], f"下限 {r[pre+'lb']:.1e} 組 {r[pre+'trip']:.1e}", "行", r["m"], "列", r["n"]) for r in H]
