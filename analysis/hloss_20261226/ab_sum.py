"""交互の走 (ab) の集計: 使い方 python3 ab_sum.py <jsonl>。hf = 前、hd = 直し。道筋 (節点・目的値) が同じかも見る"""
import json, sys, statistics as st, math, collections
R = collections.defaultdict(lambda: collections.defaultdict(dict))
for l in open(sys.argv[1]):
    r = json.loads(l); R[r["p"]][r["k"]][r["v"]] = r
L = []
for p, K in R.items():
    P = [k for k in K.values() if len(k) == 2]
    if not P: continue
    q = [k["hd"]["user"] / k["hf"]["user"] for k in P]; g = math.exp(st.mean(map(math.log, q)))
    same = len({(x["nodes"], x["obj"]) for k in P for x in k.values()}) == 1
    print(f"| {p} | {len(P)} | {st.median(k['hf']['user'] for k in P):.2f} | {st.median(k['hd']['user'] for k in P):.2f} | {g:.3f} | {min(q):.3f}〜{max(q):.3f} | {'同じ' if same else '違う'} |"); L.append(g)
print("幾何平均", round(math.exp(st.mean(map(math.log, L))), 3))
