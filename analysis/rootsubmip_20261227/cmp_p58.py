"""python3 cmp_p58.py res_p*.jsonl [--th 比]: P58 の腕ごとの幾何平均 (秒+1、+10)・解けた数、既定との 1 本ごとの差、道筋 (ノード数・値・下界) が既定と同じ本数"""
import json, sys, math, collections
R = [json.loads(l) for f in sys.argv[1:] for l in open(f)]
D = collections.defaultdict(dict)
for r in R:
    p, _, q = r["problem"].partition("__q"); D[(p, q or "0")][r["tag"].split("_")[0]] = r["result"]
A = [a for a in ("def", "nrpe", "nrpek") if any(a in d for d in D.values())]; T = lambda x: min(x.get("time") or 60, 60) if x["status"] == "optimal" else 60.0
gm = lambda v, s: math.exp(sum(math.log(x + s) for x in v) / len(v)) - s
for q in "012":
    K = [k for k in D if k[1] == q and len(D[k]) == len(A)]
    if not K: continue
    for a in A:
        r = lambda s: math.exp(sum(math.log((T(D[k][a]) + s) / (T(D[k]["def"]) + s)) for k in K) / len(K))
        print(f"q{q} {a:6} n {len(K)} 解けた {sum(D[k][a]['status']=='optimal' for k in K)} gm+1 {gm([T(D[k][a]) for k in K],1):.3f} 比+1 {r(1):.4f} 比+10 {r(10):.4f}")
K = [k for k in D if len(D[k]) == len(A)]
for a in A[1:]:
    r = lambda s: math.exp(sum(math.log((T(D[k][a]) + s) / (T(D[k]["def"]) + s)) for k in K) / len(K)); print(f"計 {a} n {len(K)} 比+1 {r(1):.4f} 比+10 {r(10):.4f}")
    same = [k for k in K if D[k][a]["status"] == D[k]["def"]["status"] == "optimal" and D[k][a]["nodes"] == D[k]["def"]["nodes"]]
    both = [k for k in K if D[k][a]["status"] == D[k]["def"]["status"] == "optimal"]
    print(f"  両方最適 {len(both)}、うちノード数が同じ {len(same)}")
    x = lambda s: math.exp(sum(math.log((T(D[k][a]) + s) / (T(D[k]["def"]) + s)) for k in same) / len(same)); print(f"  ノード数が同じ組の比+1 {x(1):.4f} (計時の揺れの目安)")
    for k in sorted(K, key=lambda k: -abs(math.log((T(D[k][a]) + 1) / (T(D[k]["def"]) + 1)))):
        d, e = D[k]["def"], D[k][a]; z = (T(e) + 1) / (T(d) + 1)
        if k not in same and not (d["status"] == e["status"] != "optimal"): print(f"  {k[0]:26} q{k[1]} {d['status'][:4]}→{e['status'][:4]} {T(d):6.2f} → {T(e):6.2f} ({z:.2f}) n {d['nodes']} → {e['nodes']}")
bad = [(k, a, D[k][a]["objective"], D[k]["def"]["objective"]) for k in K for a in A[1:] if D[k][a]["status"] == D[k]["def"]["status"] == "optimal" and abs(D[k][a]["objective"] - D[k]["def"]["objective"]) > 1e-4 * max(1, abs(D[k]["def"]["objective"]))]
print("最適値の食い違い", bad); print("状態", collections.Counter((r["tag"], r["result"]["status"]) for r in R))
print("警告", [(r["tag"], r["problem"], str(r["result"]["warn"])[:120]) for r in R if r["result"].get("warn")])
