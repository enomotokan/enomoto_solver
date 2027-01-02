"""版ごとに、返した解の絶対の破れと、解なしの問題への「最適」を数える: xfabs.py <置き場> <版>...  整数の列は丸め、連続の列はそのまま、有理数で確かめる (境界と行の破れの大きい方)。
解なし = HiGHS とほかの全部の版が「解なし」か、最適と答えた走の解がどれも絶対で 1e-5 より大きく破る種。"""
import collections, glob, json, os, sys
from fractions import Fraction as F
from xf import gen, INF
fr = lambda v: F(repr(float(v))); D = collections.defaultdict(dict)  # noqa: E731
for f in glob.glob(sys.argv[1] + "/*.jsonl"):
    v, t, _, th = os.path.basename(f)[:-6].split("_")
    for l in open(f): r = json.loads(l); D[t, r["s"]][v, th] = r
n = collections.Counter(); L = collections.defaultdict(list)
for (t, sd), W in sorted(D.items()):
    R, c, lb, ub, I = gen(t, sd); E = {}
    for k, r in W.items():
        if r["st"].lower() != "optimal" or r["x"] is None: continue
        x = [F(round(a)) if i else fr(a) for a, i in zip(r["x"], I)]; e = max([F(0)] + [fr(a) - y for a, y in zip(lb, x) if a > -INF] + [y - fr(b) for b, y in zip(ub, x) if b < INF])
        for u, a, b in R: s = sum(fr(p) * y for p, y in zip(u, x) if p); e = max(e, fr(a) - s if a > -INF else 0, s - fr(b) if b < INF else 0)
        E[k] = float(e)
    good = [W[k]["v"] for k in E if E[k] <= 1e-5]; z = min(good) if good else None
    for k, r in W.items():
        if k[0] not in sys.argv[2:]: continue
        n[k, "走"] += 1; st = r["st"].lower(); g = None
        if k in E and E[k] > 1e-5: g = "破れた解 (解なしの問題)" if z is None else "破れた解・値も違う" if abs(r["v"] - z) > 1e-6 * max(1, abs(z)) else "破れた解・値は同じ"
        elif st == "optimal" and r["v"] > z + 1e-6 * max(1, abs(z)): g = "悪い値"
        elif st == "infeasible" and z is not None: g = "誤って解なし"
        elif st not in ("optimal", "infeasible"): g = "ほか " + st
        if g: n[k, g] += 1; L[k, g].append((t, sd, r["v"], z, "%.1e" % E.get(k, 0)))
for k in sorted(n, key=str): print(*k[0], k[1], n[k])
for k in L: print(k, "一番大きい破れ", max(float(a[4]) for a in L[k]), L[k][:12])
