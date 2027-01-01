"""既定どうしの揺れの幅と腕の位置: python spread.py 基準の腕 腕の列 結果.jsonl…。問題ごとに、残りの隙間 (解けたら 0) の既定の最小〜最大と、腕の組ごとの値。
腕が既定の幅の外に出た組だけを良・悪と数える (解けた組は秒で比べる)"""
import json, sys
from measure import V
b0, arms, D = sys.argv[1], sys.argv[2].split(","), {}
for f in sys.argv[3:]:
    for r in map(json.loads, open(f)): D[r["p"], r["arm"], r["seed"]] = r
key = lambda r: (0, r["time"]) if r["status"] in ("optimal", "infeasible") else (1, abs(r["bound"] - V[r["p"]])) if r["bound"] is not None else (2, 0)
fm = lambda k: f"{k[1]:.1f}秒" if k[0] == 0 else f"{k[1]:.6g}"
T = {a: [0, 0, 0] for a in arms}
for p in sorted({k[0] for k in D}):
    B = {s: key(r) for (q, a, s), r in D.items() if q == p and a == b0}; lo, hi = min(B.values()), max(B.values()); L = [f"{p:22} 既定 {len(B)} 組 {fm(lo)}〜{fm(hi)} (" + " ".join(f"{s}:{fm(k)}" for s, k in sorted(B.items())) + ")"]
    for a in arms:
        A = {s: key(r) for (q, x, s), r in D.items() if q == p and x == a}; g = sum(k < lo for k in A.values()); w = sum(k > hi for k in A.values()); T[a][0] += g; T[a][1] += len(A) - g - w; T[a][2] += w
        if A: L.append(f"   {a}: 幅より良 {g}・幅の中 {len(A) - g - w}・幅より悪 {w} (" + " ".join(f"{s}:{fm(k)}" for s, k in sorted(A.items())) + ")")
    print("\n".join(L))
print({a: dict(zip(("良", "中", "悪"), t)) for a, t in T.items()})
