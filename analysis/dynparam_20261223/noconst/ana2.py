"""束の判定: python3 ana2.py NC2 res2.jsonl [res2_s4_FVQq.jsonl ...]
腕ごとに (秒 + 10) の比の相乗平均と、問題で引き直す bootstrap の 95% 区間。全部 / 同じ道筋の組を 1 / mc11・timtab1・noswot を除く / 種ごと。
同じ道筋 = どちらも最適で、ノード数と目的値が同じ。両方時間切れの組は 1 とみる (秒はどちらも上限)。"""
import collections, json, math, random, sys
pre = sys.argv[1] + "_"; R = collections.defaultdict(dict)
for f in sys.argv[2:]:
    for r in map(json.loads, open(f)):
        if r["tag"].startswith(pre): R[r["tag"][len(pre):]][(r["problem"], r["seed"])] = (r["result"], r["tl"])
D = R.pop("def"); OK = ("optimal", "infeasible")
T = lambda x: min(x[0].get("time") or x[1], x[1]) if x[0]["status"] in OK else x[1]
g = lambda l: math.exp(sum(l) / len(l))
def ci(L):  # L: {問題: [log 比]}
    random.seed(1); ps = list(L); b = []
    for _ in range(4000):
        s = [x for q in random.choices(ps, k=len(ps)) for x in L[q]]; b.append(g(s))
    b.sort(); return f"{g([x for l in L.values() for x in l]):.3f} [{b[100]:.3f}, {b[3899]:.3f}]"
def no10(Z): return {k: q for k, q in Z.items() if k[0] != "10teams"}
def by(it):
    L = collections.defaultdict(list)
    for (p, s), q in it: L[p].append(q)
    return L
for a, v in sorted(R.items()):
    Q = {}; Q1 = {}; same = 0
    for k, x in v.items():
        if k not in D: continue
        d = D[k]; q = math.log((T(x) + 10) / (T(d) + 10)); Q[k] = q
        if x[0]["status"] in OK and d[0]["status"] in OK and (x[0]["nodes"], x[0]["objective"]) == (d[0]["nodes"], d[0]["objective"]): same += 1; q = 0.0
        Q1[k] = q
    ex = lambda Z: {k: q for k, q in Z.items() if k[0] not in ("mc11", "timtab1", "noswot")}
    n = lambda V: sum(V[k][0]["status"] in OK for k in Q)
    print(f"{a}: {len(Q)} 組 (同じ道筋 {same})  全部 {ci(by(Q.items()))}  同=1 {ci(by(Q1.items()))}  3 問除く {ci(by(ex(Q).items()))}  3 問除く・同=1 {ci(by(ex(Q1).items()))}  10teams 除く {ci(by(no10(Q).items()))}  解けた数 {n(D)}→{n(v)}")
    for s in sorted({k[1] for k in Q}): print(f"   種 {s}: {ci(by((k, q) for k, q in Q.items() if k[1] == s))}")
    o = sorted((q, k) for k, q in Q1.items() if abs(q) > math.log(1.1))
    print("   1 割を超えて動いた組:", "; ".join(f"{k[0]}/s{k[1]} {T(D[k]):.0f}→{T(v[k]):.0f}" for q, k in o))
    bad = [k for k in Q if v[k][0]["status"] == D[k][0]["status"] == "optimal" and abs(v[k][0]["objective"] - D[k][0]["objective"]) > 1e-4 * max(1, abs(D[k][0]["objective"]))]
    if bad: print("   目的値の食い違い", bad)
    cr = [k for k in Q if v[k][0]["status"] == "crash"]
    if cr: print("   crash", cr)
