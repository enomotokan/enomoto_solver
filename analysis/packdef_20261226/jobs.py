"""既定 (def)・PACKCNT だけ (cnt)・PACKALNS だけ (alns) の一覧を作る。python3 jobs.py → jobs_1t.json・jobs_4t.json・jobs_ext.json と、回さずに 1 と置く組 same.json。
cnt は検出の結果 (品目・箱の数、割合) が既定と同じ問題では道筋が同じ、alns は既定で形のない問題では道筋が同じはずなので回さない。
1T 種 1 では実問題の全部と、自作のうちそれぞれ 4 問を確かめに回す。"""
import json
d = {(r["problem"], r["cnt"]): r["det"] or "" for f in ("det_bp.jsonl", "det240.jsonl") for r in map(json.loads, open(f))}
d["bp20", 1] = "fire (読めず。前の版で確かめた)"
E = {"def": {}, "cnt": {"ENOMOTO_MIP_PACKCNT": "1"}, "alns": {"ENOMOTO_MIP_PACKALNS": "1"}}
fire = lambda p, c: d.get((p, c), "").startswith("fire")
R9 = ["30n20b8", "neos-1223462", "neos-3083819-nubu", "neos-5178119-nalagi", "neos-826650", "neos-827175", "ns1116954", "s250r10", "supportcase18"]; B = [f"bp{i:02d}" for i in range(60)]
moves = lambda p, t: t == "def" or (d[p, 0] != d[p, 1] if t == "cnt" else fire(p, 0))
S = []; chk = {t: [p for p in B if not moves(p, t)][:4] for t in ("cnt", "alns")}
def mk(P, nt, seeds, tl):
    J = []
    for s in seeds:
        for i, p in enumerate(P):
            T = []
            for t in E:
                if moves(p, t) or nt == 1 and s == 1 and (p in R9 or p in chk.get(t, [])): T.append(t)
                else: S.append([p, s, nt, t])
            k = (i + s) % len(T); J += [[p, s, tl(p), nt, t, E[t]] for t in T[k:] + T[:k]]
    return J
tl = lambda p: 60 if p.startswith("bp") else 300
j1 = mk(R9 + B, 1, (1, 2, 3), tl); j4 = mk(R9 + B, 4, (1, 2), tl)
X = sorted({p for p, c in d if fire(p, c)} - set(R9) - set(B)); jx = mk(X, 1, (1,), tl) + mk(X, 4, (1,), tl)
for n, J in (("1t", j1), ("4t", j4), ("ext", jx)): json.dump(J, open(f"jobs_{n}.json", "w")); print(n, len(J))
json.dump(S, open("same.json", "w")); print("1 と置く", len(S), "追加の問題", len(X), X)
