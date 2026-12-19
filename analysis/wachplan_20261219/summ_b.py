"""P58 の b と既定の比べの集計: python analysis/wachplan_20261219/summ_b.py 結果.jsonl
- 時間の比 b/def の幾何平均 (時間は 1 秒で下を切る、時間切れは 60 秒)、解けた数、目的値の食い違い、1.3 倍を超えて違った問題を出す。"""
import json, math, sys
d = {}
for l in open(sys.argv[1]):
    r = json.loads(l); x = r["result"]
    d.setdefault(r["problem"], {})[r["cfg"].split("_")[0]] = x
ls, n = [], {"b": 0, "def": 0}
for p, a in sorted(d.items()):
    if set(a) != {"b", "def"}: continue
    for k in a: n[k] += a[k]["status"] == "optimal"
    tb, td = (max(1.0, a[k]["time"]) for k in ("b", "def"))
    ls.append(math.log(tb / td))
    ob, od = a["b"].get("objective"), a["def"].get("objective")
    if a["b"]["status"] == a["def"]["status"] == "optimal" and abs(ob - od) > 1e-6 * max(1, abs(od)):
        print("目的値が違う:", p, ob, od)
    if abs(math.log(tb / td)) > math.log(1.3):
        print(f"{p}: def {a['def']['status']} {a['def']['time']:.1f} 秒 {a['def']['nodes']} ノード → b {a['b']['status']} {a['b']['time']:.1f} 秒 {a['b']['nodes']} ノード")
print(f"{len(ls)} 問、b/def の幾何平均 {math.exp(sum(ls) / len(ls)):.3f}、解けた数 b {n['b']}・def {n['def']}")
