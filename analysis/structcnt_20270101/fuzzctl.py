"""対照 L が、打ち切り値より良い解を切らないか: python3 -W ignore fuzzctl.py <種の始め> <回数>"""
import sys, numpy as np, highspy, tempfile
from collections import Counter
N = sys.argv[1:]; sys.argv = ["x", "0", "0"]
import fuzz, bound, detect, ctl
f = tempfile.mktemp(suffix=".mps"); C = Counter()
for s in range(int(N[0]), int(N[0]) + int(N[1])):
    rng = np.random.default_rng(s); fuzz.gen(rng, f); p = detect.load(f); o = fuzz.val(p)
    if not np.isfinite(o): continue
    h = bound.hi(p); h.run(); sl = h.getSolution(); lp = dict(L=h.getInfo().objective_function_value, y=bound.rowval(p, np.array(sl.row_dual))[0], d=np.array(sl.col_dual), step=0.); ub = o + rng.integers(0, 4); T = {}
    for k, st in detect.all_(p)[0].items():
        r, base, ours, D = ctl.ctl(p, k, st, lp, o, ub, 2, rng)
        for z in base.cuts:
            A, CC, rl, ru, _ = ctl.system(p, D, z); J = np.flatnonzero(p.int & (p.up - p.lo == 1)).tolist(); got, _, _ = ctl.probe(p, A, CC, rl, ru, J, 9); s2, why = ctl.cpsat(p, A, rl, ru, [j for j in J if j not in got], 5)
            for nm, G in (("1 段目", got), ("2 段目", s2[0] if s2 else ())):
                for j in G:
                    for v in (p.lo[j], p.up[j]):
                        if (j, v) not in T: T[j, v] = fuzz.val(p, j, v)
                    assert min(1, 1) and sum(T[j, v] <= z - 1e-6 for v in (p.lo[j], p.up[j])) <= 1, ("誤り", nm, s, k, j, z, T[j, p.lo[j]], T[j, p.up[j]]); C[nm] += 1
        for q in r["ctl"]: C["構造"] += q["struct"]; C["うち 1 段目"] += q["L1"]
print(dict(C), "誤り 0")
