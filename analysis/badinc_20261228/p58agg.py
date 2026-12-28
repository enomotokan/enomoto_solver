#!/usr/bin/env python3
"""P58 の集計: 並びごとと全部の (秒+10) の幾何平均の比 (解けない走は 60 秒)、問題の塊での 95% 区間 (ブートストラップ)、解けた数、大きく動いた問題。
python3 p58agg.py 腕,… [札の頭 (既定 p58、bc の回は p58b)]"""
import glob, json, math, random, sys
from collections import defaultdict
from pathlib import Path
PRE = sys.argv[2] if len(sys.argv) > 2 else "p58"; D = Path(__file__).parent; T = defaultdict(dict); Z = defaultdict(set)
for f in D.glob(f"res_{PRE}_*.jsonl"):
    for l in open(f):
        d = json.loads(l); a, q = d["tag"][len(PRE):].rsplit("_", 1); r = d["result"]; p = d["problem"].removesuffix("_" + q)
        ok = r.get("status") == "optimal"; T[p, q][a] = min(r["time"], 60.0) if ok else 60.0
        if ok: Z[p].add((round(r["objective"], 6 - int(math.log10(abs(r["objective"]) + 1))), a, q))
        if r.get("status") not in ("optimal", "time_limit"): print("異常", d["tag"], d["problem"], r)
for p, z in sorted(Z.items()):
    v = [x[0] for x in z]
    if max(v) - min(v) > 2e-4 * max(1, abs(v[0])): print("最適値の不一致", p, sorted(z))
for a in sys.argv[1].split(","):
    P = sorted({p for p, _ in T}); rnd = random.Random(1)
    L = {p: {q: math.log((T[p, q][a] + 10) / (T[p, q]["def"] + 10)) for q in ("x1", "q1", "q2") if a in T[p, q] and "def" in T[p, q]} for p in P}
    for q in ("x1", "q1", "q2"):
        v = [L[p][q] for p in P if q in L[p]]
        if v: print(a, q, len(v), "比 %.3f" % math.exp(sum(v) / len(v)), "解けた", sum(T[p, q]["def"] < 60 for p in P if q in L[p]), "→", sum(T[p, q][a] < 60 for p in P if q in L[p]))
    m = [list(L[p].values()) for p in P if L[p]]; mean = lambda s: math.exp(sum(map(sum, s)) / sum(map(len, s)))
    b = sorted(mean([rnd.choice(m) for _ in m]) for _ in range(4000))
    print(a, "全部 比 %.3f [%.3f, %.3f]" % (mean(m), b[100], b[3899]))
    w = sorted((sum(L[p].values()) / len(L[p]), p) for p in P if L[p])
    for x, p in w[:6] + w[-8:]: print("   %-22s %.2f " % (p, math.exp(x)), " ".join(f"{q}:{T[p, q]['def']:.1f}→{T[p, q][a]:.1f}" for q in L[p]))
