"""値ごとの確かめの表: python3 ana1.py res1.jsonl [札の頭 NC1]
腕ごとに、問題ごとの 秒 (def の秒、ノード数の比) と (秒 + 10) の比。= はノード数・下界が同じ (同じ道筋とみる)。目的値の食い違いも見る。"""
import json, math, sys, collections
pre = (sys.argv[2] if len(sys.argv) > 2 else "NC1") + "_"
R = collections.defaultdict(dict)
for r in map(json.loads, open(sys.argv[1])):
    if r["tag"].startswith(pre): R[r["tag"][len(pre):]][(r["problem"], r["seed"])] = (r["result"], r["tl"])
def T(x): r, tl = x; return min(r.get("time") or tl, tl) if r["status"] in ("optimal", "infeasible") else tl
D = R.pop("def")
for k in D:
    ob = {a: R[a][k][0]["objective"] for a in R if k in R[a] and R[a][k][0]["status"] == "optimal"}
    if D[k][0]["status"] == "optimal": ob["def"] = D[k][0]["objective"]
    if ob and max(ob.values()) - min(ob.values()) > 1e-4 * max(1, abs(min(ob.values()))): print("目的値の食い違い", k, ob)
for a, v in R.items():
    L = []; L1 = []; o = []
    for k, x in v.items():
        d = D[k]; t, u = T(x), T(d); q = math.log((t + 10) / (u + 10))
        both_tl = x[0]["status"] == d[0]["status"] == "time_limit"
        same = not both_tl and (x[0].get("nodes"), x[0].get("objective")) == (d[0].get("nodes"), d[0].get("objective"))
        L.append(q); L1.append(0 if same else q)
        o.append(f"{k[0]} {u:.0f}→{t:.0f}" + ("=" if same else "") + ("" if both_tl or same else f" (n {d[0].get('nodes')}→{x[0].get('nodes')})"))
    g = lambda l: math.exp(sum(l) / len(l))
    print(f"{a:6s} {g(L):.3f} 同=1 {g(L1):.3f} 最悪 {math.exp(max(L)):.2f} | " + "; ".join(o))
