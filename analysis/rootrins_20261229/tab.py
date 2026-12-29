"""python3 tab.py 結果.jsonl: 項目 × 打ち切り値の有無 × 腕ごとに、種ごとの 値@秒(ノード) を並べる"""
import json, sys
D = {}
for r in map(json.loads, open(sys.argv[1])): D.setdefault((r["item"], "切なし" if r["cut"] is None else "切あり", r["arm"]), {})[r["seed"]] = r
for k in sorted(D): print("| " + " | ".join(k) + " | " + " | ".join("なし" + f"@{r['time']:.0f}({r['nodes']})" if r.get("obj") is None else f"{r['obj']:.7g}@{r['time']:.0f}({r['nodes']})" if "time" in r else "落ちた" for _, r in sorted(D[k].items())) + " |")
