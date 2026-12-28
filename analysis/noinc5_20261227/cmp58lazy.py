"""python3 cmp58lazy.py path58lazy.jsonl: P58 の既定と DSE_LAZY=t の道筋の比べ (count_lazy.py の出力)。解けた組は状態・ノード数・値・下界・解の並び、時間切れは解の並びだけを見る。"""
import json, sys
R = {(r["p"], r["q"], r["arm"]): r for r in map(json.loads, open(sys.argv[1]))}; same = tl = n = 0
k = lambda r: [r[x] for x in ("status", "nodes", "objective", "bound")] + [r["inc"]]
for (p, q, a), r in R.items():
    if a != "def": continue
    b = R.get((p, q, "t"))
    if b is None: print("t なし", p, q); continue
    n += 1; pol = r["polish"][0] or b["polish"][0]
    if pol: print("仕上げあり", p, q, r["polish"], b["polish"], r["exact"], b["exact"], b["lazy"])
    if k(r) == k(b): same += 1
    elif r["status"] == b["status"] == "time_limit" and all(x == y for x, y in zip(r["inc"], b["inc"])): tl += 1
    else: print("違い", "仕上げあり" if pol else "仕上げなし", p, q, k(r)[:4], k(b)[:4], r["inc"][-2:], b["inc"][-2:])
print("組", n, "同じ", same, "両方時間切れで解の並びが同じ", tl)
