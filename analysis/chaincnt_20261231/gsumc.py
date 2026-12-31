"""C の追加 (G) の集計: python3 gsumc.py"""
import json, os
D = os.path.dirname(os.path.abspath(__file__)); L = [json.loads(l) for l in open(D + "/cntg.jsonl")]; print("失敗:", [(r["p"], r["err"]) for r in L if "err" in r]); L = [r for r in L if "err" not in r and r["nb"]]
q = lambda v, t: (sorted(v) or [0])[min(len(v) - 1, int(t * len(v)))]
print(f"0-1 列のある {len(L)} 問\n| 組の作り方 | 組がある | 列の半分以上を覆う | 9 割以上 | 覆う列 中央値 (組のある問題) | 外せる行 中央値・上位 1/4 | 外せる非零 中央値・上位 1/4 |\n|---|---|---|---|---|---|---|")
for k in ("rowL", "rowR", "clqL", "clqR"):
    v = [r[k] for r in L]; w = [x for x in v if x[0]]
    print(f"| {k} | {len(w)} | {sum(x[1] >= .5 for x in v)} | {sum(x[1] >= .9 for x in v)} | {q([x[1] for x in w], .5):.0%} | {q([x[2] for x in w], .5):.1%}・{q([x[2] for x in w], .75):.1%} | {q([x[3] for x in w], .5):.1%}・{q([x[3] for x in w], .75):.1%} |")
print("1 列が 2 つ以上の「ちょうど 1 つ」に入る問題:", sum(r["eq2p"] > 0 for r in L), " うちその列が 0-1 列の半分以上:", sum(r["eq2p"] >= .5 * r["nb"] for r in L), " 「ちょうど 1 つ」がある問題:", sum(r["eq1"] > 0 for r in L))
