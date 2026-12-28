"""既定 (def) を 1 とした、ずっと巡回 (rot) の (秒 + 10) の比。python3 tab.py。並べ替え q1・q2 は組ごとと、×1・q1・q2 の 3 通りの平均 (問題ごとに平均してから) を出す。"""
import json, math, re, statistics as st, os
D = {}
for l in open("res.jsonl"):
    r = json.loads(l); m = re.search(r"perm_mps/(.*)_q(\d)\.mps", r["problem"]); p, q = (m[1], int(m[2])) if m else (r["problem"], 0)
    D[(r["tag"], p, q, r["seed"], r["nt"])] = r["result"]
X = {"mc11", "timtab1", "noswot"}
def ci(v):
    if len(v) < 2: return "-"
    m = st.mean(v); s = 1.96 * st.stdev(v) / math.sqrt(len(v)); return f"{math.exp(m):.3f} ({math.exp(m-s):.3f}〜{math.exp(m+s):.3f})"
A = {}
for nt, q, s in sorted({(k[4], k[2], k[3]) for k in D}):
    R = {p: (D[("def", p, q, s, nt)], D[("rot", p, q, s, nt)]) for t, p, a, b, c in D if t == "def" and (a, b, c) == (q, s, nt) and ("rot", p, q, s, nt) in D}
    L = {p: math.log((b["time"] + 10) / (a["time"] + 10)) for p, (a, b) in R.items()}; A[(nt, q, s)] = L
    same = {p for p, (a, b) in R.items() if nt == 1 and a["status"] == b["status"] == "optimal" and all(a.get(k) == b.get(k) for k in ("nodes", "objective", "bound"))}
    print(f"## {nt}T {'×1' if not q else f'q{q}'} 種 {s}: {len(L)} 問 比 {ci(list(L.values()))} | 同じ道筋 ({len(same)} 問) を 1: {ci([0. if p in same else x for p, x in L.items()])} | mc11・timtab1・noswot を除く {ci([x for p, x in L.items() if p not in X])} | 10teams も {ci([x for p, x in L.items() if p not in X | {'10teams'}])}")
    ob = [(b.get("objective") if b.get("objective") is not None else math.inf, a.get("objective") if a.get("objective") is not None else math.inf) for a, b in R.values()]
    print("  解けた 既定→rot", *(sum(v[i]["status"] == "optimal" for v in R.values()) for i in (0, 1)), " 目的値 小さい/大きい", sum(b < a - 1e-6 * max(1, abs(a) if a < math.inf else 1) for b, a in ob), sum(b > a + 1e-6 * max(1, abs(a)) for b, a in ob if a < math.inf))
    for p, x in sorted(L.items(), key=lambda z: z[1]):
        if abs(x) > math.log(1.2): print(f"   {p} {math.exp(x):.2f} {R[p][0]['status'][:4]} {R[p][0]['time']:.1f} → {R[p][1]['status'][:4]} {R[p][1]['time']:.1f}")
for nt, n in ((1, 3), (4, 2), (4, 3)):
    K = [k for k in A if k[0] == nt]
    if len(K) >= n: C = set.intersection(*(set(A[k]) for k in K)); print(f"## {nt}T {len(K)} 通りの平均: {len(C)} 問 {ci([st.mean(A[k][p] for k in K) for p in C])}")
print("## P58 全体 (候補の外の 42 問は比 1)")
for nt in (1, 4):
    K = [k for k in A if k[0] == nt and len(A[k]) == 16]
    for k in K + [None]:
        v = {p: (A[k][p] if k else st.mean(A[q][p] for q in K)) for p in A[K[0]]}
        print(f"  {nt}T {k or f'{len(K)} 通りの平均'}: {ci(list(v.values()) + [0.] * 42)} | mc11・timtab1・noswot を除く {ci([x for p, x in v.items() if p not in X] + [0.] * 41)}")
    if nt == 4:
        for p, x in sorted(v.items(), key=lambda z: z[1]): print(f"   {p}", *(f"{math.exp(A[k][p]):.2f}" for k in K), f"平均 {math.exp(x):.2f}")
