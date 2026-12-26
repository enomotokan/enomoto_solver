"""PACKCNT + PACKALNS (cntpack) と切 (def) の (秒 + 10) の比。python3 tab4.py res.jsonl jobs.json [種] [def 以外の札]
「同じ道筋を 1」は、箱詰めの形が見つからない問題 (道筋が同じはずのもの) の比を 1 と置いた値。"""
import json, math, sys
SH = {"30n20b8", "neos-1223462", "neos-3083819-nubu", "neos-5178119-nalagi", "neos-826650", "neos-827175", "ns1116954", "s250r10", "supportcase18"}
tag = sys.argv[4] if len(sys.argv) > 4 else "cntpack"; D = {}
for l in open(sys.argv[1]):
    r = json.loads(l); D[(r["tag"], r["problem"], r["seed"], r["nt"])] = r["result"]
K = sorted({(j[0], j[1], j[3]) for j in json.load(open(sys.argv[2])) if len(sys.argv) < 4 or str(j[1]) == sys.argv[3]})
def st(n, L):
    m = sum(L) / len(L); s = 1.96 * (sum((x - m) ** 2 for x in L) / max(len(L) - 1, 1) / len(L)) ** .5
    print(f"{n}: {len(L)} 組 {math.exp(m):.3f} ({math.exp(m - s):.3f}〜{math.exp(m + s):.3f})")
R = {}
for k in K:
    a, b = D.get(("def", *k)), D.get((tag, *k))
    if a and b: R[k] = (a, b, math.log((b["time"] + 10) / (a["time"] + 10)))
    else: print("欠け", k)
sh = lambda p: p in SH or p.startswith("bp") and p[2:].isdigit()
st("全部", [v[2] for v in R.values()]); st("同じ道筋を 1", [v[2] if sh(k[0]) else 0. for k, v in R.items()])
ex = {"mc11", "timtab1", "noswot"}; st("mc11・timtab1・noswot を除く", [v[2] for k, v in R.items() if k[0] not in ex]); st("10teams も除く", [v[2] for k, v in R.items() if k[0] not in ex | {"10teams"}])
print("解けた 入/切", *(sum(v[i]["status"] == "optimal" for v in R.values()) for i in (1, 0)))
up = dn = 0
for k, (a, b, x) in R.items():
    d = (b.get("objective", 1e300) or 0) - (a.get("objective", 1e300) or 0); up += d > 1e-6 * abs(a.get("objective") or 1); dn += d < -1e-6 * abs(a.get("objective") or 1)
    if abs(x) > math.log(1.2): print(k, f"{math.exp(x):.2f}", a["status"], round(a["time"], 1), "→", b["status"], round(b["time"], 1))
print("目的値の差 (小さい/大きい)", dn, up)
