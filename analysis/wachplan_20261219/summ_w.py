"""P58 の形 A と既定の比べの集計: python analysis/wachplan_20261219/summ_w.py 結果.jsonl A [B=def]
- 時間の比 A/B の幾何平均 (時間は 1 秒で下を切る、時間切れは 60 秒)、解けた数、目的値の食い違い、1.3 倍を超えて違った問題を出す。"""
import json, math, sys
fa = sys.argv[2]; fb = sys.argv[3] if len(sys.argv) > 3 else "def"
d = {}
for l in open(sys.argv[1]):
    r = json.loads(l); x = r["result"]
    d.setdefault(r["problem"], {})[r["cfg"].split("_")[0]] = x
ls, n = [], {fa: 0, fb: 0}
for p, a in sorted(d.items()):
    if fa not in a or fb not in a: continue
    for k in (fa, fb): n[k] += a[k]["status"] == "optimal"
    ta, tb = (max(1.0, a[k]["time"]) for k in (fa, fb))
    ls.append(math.log(ta / tb))
    oa, ob = a[fa].get("objective"), a[fb].get("objective")
    if a[fa]["status"] == a[fb]["status"] == "optimal" and abs(oa - ob) > 1e-6 * max(1, abs(ob)):
        print("目的値が違う:", p, oa, ob)
    if abs(math.log(ta / tb)) > math.log(1.3):
        print(f"{p}: {fb} {a[fb]['status']} {a[fb]['time']:.1f} 秒 {a[fb]['nodes']} ノード → {fa} {a[fa]['status']} {a[fa]['time']:.1f} 秒 {a[fa]['nodes']} ノード")
print(f"{len(ls)} 問、{fa}/{fb} の幾何平均 {math.exp(sum(ls) / len(ls)):.3f}、解けた数 {fa} {n[fa]}・{fb} {n[fb]}")
