"""eqact.jsonl の表: python3 eqtab.py <jsonl>"""
import json, sys
R = [json.loads(l) for l in open(sys.argv[1])]; c = lambda r: r.get("cont", 0) + r.get("gen", 0) + r.get("fix01", 0)
print(len(R), "問。失敗", [(r["p"], r["err"][:60]) for r in R if "err" in r], "途中まで", [(r["p"], r["cut"]) for r in R if "cut" in r], "「ちょうど 1 つ」の等式あり", sum(r.get("groups", 0) > 0 for r in R), "実行不能になる列", [(r["p"], r["bad"]) for r in R if r.get("bad")])
print("| 問題 | 行×列 | 締まる列: 連続 / 整数 / 0-1 の固定 | うち目的の列 | 例 (列、下限・上限 前 → 後) | 秒 |\n|---|---|---|---|---|---|")
for r in sorted(R, key=lambda r: -c(r)):
    if c(r): print(f"| {r['p']} | {r['m']}×{r['n']} | {r['cont']} / {r['gen']} / {r['fix01']} | {r['nobj']} | " + " ".join("%s [%g, %g] → [%g, %g]" % tuple(o) for o in r["obj"][:1]) + f" | {r['s']} |")
