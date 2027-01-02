"""腕を横に並べる: python3.13 tab2.py 版 腕,腕.. @組 [5]。伸び % = (腕 − base) ÷ (最適 − base)。どれかの腕で |伸び| が線 (既定 5%) 以上の問題だけ。右は秒。終わりに 伸び・下がりの数と秒の和"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent; ver, A = sys.argv[1], sys.argv[2].split(","); S = json.load(open(D / "sets.json")); P = [p for a in sys.argv[3].split(",") for p in S[a[1:]]]; th = float(sys.argv[4]) if len(sys.argv) > 4 else 5
opt = {t[1]: float(t[2]) for t in map(str.split, open(D.parents[0] / "coll2017_20261219/raw/miplib2017-v38.solu")) if len(t) > 2 and t[0] in ("=opt=", "=best=")}
R = {(r["p"], r["arm"]): r for r in map(json.loads, open(D / "rootcmp.jsonl")) if r["ver"] == ver}; C = {a: [0, 0, 0., 0] for a in A}; n = 0; t0 = 0.; over = []
print("| 問題 | 元 | 最適値 | " + " | ".join(A) + " | 秒 (元 → " + " / ".join(A) + ") |\n|" + "---|" * (len(A) + 4))
for p in P:
    r = [R.get((p, a)) for a in ["base"] + A]
    if None in r or p not in opt: continue
    n += 1; o = opt[p]; z = [q["bound"] for q in r]; t0 += r[0]["wall"]
    for a, q in zip(A, r[1:]): C[a][2] += q["wall"]
    if z[0] is None or abs(z[0]) > 1e19: continue
    s = 1 if z[0] <= o + 1e-6 * max(1, abs(o)) else -1; g = s * (o - z[0]); over += [(p, a, v) for a, v in zip(A, z[1:]) if v is not None and s * (v - o) > 1e-5 * max(1, abs(o))]
    if g <= 1e-4 * max(abs(o), 1e-3): continue
    f = [None if v is None or abs(v) > 1e19 else 100 * s * (v - z[0]) / g for v in z[1:]]
    for a, v in zip(A, f): C[a][0] += v is not None and v >= th; C[a][1] += v is None or v <= -th; C[a][3] += max(-100, min(100, v if v is not None else -100))
    if any(v is None or abs(v) >= th for v in f): print(f"| {p} | {z[0]:.6g} | {o:.6g} | " + " | ".join("-" if v is None else f"{v:+.0f}" for v in f) + f" | {r[0]['wall']} → " + " / ".join(str(q["wall"]) for q in r[1:]) + " |")
print(f"\n{n} 問、元の秒の和 {t0:.0f}、最適値越え {over}"); [print(f"- {a}: 伸び {c[0]}・下がり {c[1]}・伸びの和 {c[3]:.0f}・秒の和 {c[2]:.0f}") for a, c in C.items()]
