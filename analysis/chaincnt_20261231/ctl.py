"""対照: python3 ctl.py。(1) 混ぜた形の揺れ = 同じ f0 を f.jsonl と f3.jsonl で比べる。(2) 局所最適の点の逆向き = 腕が 0/3 で b が 2/3 以上の点。
(3) 点ごとの終わりの値 (出発の値も含む、種 3 つの中央値) の b との勝ち負け"""
import json, statistics as S, collections, os
os.chdir(os.path.dirname(os.path.abspath(__file__))); inf = float("inf"); L = lambda f: [json.loads(l) for l in open(f)]
less = lambda x, y: x < y - 1e-6 * max(1, abs(y)) if y < inf else x < inf
def wl(A, B):
    w, l = [], []
    for p in sorted(A.keys() & B.keys()):
        if len(A[p]) < 3 or len(B[p]) < 3: continue
        a = sum(less(A[p][s], B[p][s]) for s in A[p]); b = sum(less(B[p][s], A[p][s]) for s in A[p])
        if a >= 2: w.append(p)
        if b >= 2: l.append(p)
    return w, l
M = {}
for f in ("f.jsonl", "f3.jsonl"):
    for r in L(f):
        if r["kind"] == "mix": M.setdefault((f, r["arm"]), collections.defaultdict(dict))[r["p"]][r["seed"]] = inf if r["obj"] is None else r["obj"]
A, B = M["f.jsonl", "f0"], M["f3.jsonl", "f0"]; w, l = wl(A, B)
print(f"(1) 同じ f0 どうし: 良い {len(w)} {w}・悪い {len(l)} {l}")
for f, a in (("f.jsonl", "f1"), ("f.jsonl", "f2"), ("f3.jsonl", "f3")):
    X = [wl(M[f, a], Y) for Y in (A, B)]; print(f"  {a}: f0 のどちらと比べても良い {len(set(X[0][0]) & set(X[1][0]))} {sorted(set(X[0][0]) & set(X[1][0]))}・悪い {len(set(X[0][1]) & set(X[1][1]))} {sorted(set(X[0][1]) & set(X[1][1]))}")
G = collections.defaultdict(lambda: collections.defaultdict(list))
for r in L("b.jsonl"):
    if r["kind"] == "run": G[r["p"], r["pt"]][r["arm"]].append(r)
for a in "krt":
    n = lambda v: sum(r["obj"] is not None for r in v); Q = [(k, v) for k, v in G.items() if a in v]
    e = [k for k, v in Q if n(v["b"]) == 0 and n(v[a]) >= 2]; i = [k for k, v in Q if n(v[a]) == 0 and n(v["b"]) >= 2]
    c = collections.defaultdict(lambda: [0, 0]); t = [0, 0]
    for k, v in Q:
        m = lambda v: S.median([r["obj"] if r["obj"] is not None else (inf if r["z0"] is None else r["z0"]) for r in v]); x, y = m(v[a]), m(v["b"])
        for j, z in enumerate((less(x, y), less(y, x))): c[k[0]][j] += z; t[j] += z
    print(f"(2) {a}: b だけ動けない {len(e)} 点 {len({k[0] for k in e})} 問・{a} だけ動けない {len(i)} 点 {len({k[0] for k in i})} 問 {sorted({k[0] for k in i})}")
    P = [p for p, (w, l) in c.items() if w > l]; N = [p for p, (w, l) in c.items() if w < l]; print(f"(3) {a}: 点で {t[0]} 勝 {t[1]} 負 (全 {len(Q)} 点)、問題で 勝ち {len(P)} {P}・負け {len(N)} {N}")
for f, a in (("f.jsonl", "f1"), ("f.jsonl", "f2"), ("f3.jsonl", "f3")):
    X = M[f, a]; W, N = [], []
    for p in sorted(X):
        x, y = list(X[p].values()), list(A[p].values()) + list(B[p].values())
        if len(x) == 3 and len(y) == 6:
            if less(max(x), min(y)): W.append(p)
            if less(max(y), min(x)): N.append(p)
    print(f"(4) {a}: 3 回全部が f0 の 6 回全部より良い {len(W)} {W}・悪い {len(N)} {N} (揺れだけなら片側で 1 問あたり 1/84)")
