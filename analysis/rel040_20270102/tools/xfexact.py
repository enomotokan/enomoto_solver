"""挙がった走を有理数で仕分ける: xfexact.py <置き場> <版> [型]。使える解の全部の列を、整数に 1e-5 以内なら整数に丸め、MPS に書いた値 (repr の小数そのもの) で行・境界を誤差なしに確かめる。
「本当の誤答」= 破れが厳密に 0 (行は絶対 1e-9 まで。初めは相対 1e-12 だったが、値 1e9 の行で 1e-3 の破れを許してしまうので 2027-01-02 07:45 に直した) の解が、版の「最適」より 線 tol (絶対 1e-6 と相対 1e-9 の大きい方。1e-9 はソルバーが解の良し悪しを比べる時の許容で、0.3.11 も同じ。初めは相対 1e-6 で、値 1e9 の型で差 1000 までの誤答を見逃していたので 2027-01-02 10:10 に直した) を超えて良い・「解なし」なのにその解がある。残りは「端」(境界・行を許容の内で破った解との差)。"""
import collections, glob, json, os, sys
from fractions import Fraction as F
from xf import gen, INF
O, ver = sys.argv[1:3]; D = collections.defaultdict(dict); fr = lambda v: F(repr(float(v)))  # noqa: E731
for f in glob.glob(O + "/*.jsonl"):
    v, t, _, th = os.path.basename(f)[:-6].split("_")
    for l in open(f): r = json.loads(l); D[t, r["s"]][v, th] = r
tol = lambda o: max(1e-6, 1.01e-9 * abs(o))  # noqa: E731
C = collections.Counter(); T = collections.defaultdict(list)
for (t, sd), W in sorted(D.items()):
    for (v, th), r in W.items():
        if v != ver or r["st"].lower() not in ("optimal", "infeasible"): continue
        o = None if r["x"] is None else r["v"]; c0 = None
        for k, q in W.items():
            if q["x"] is None or k == (v, th) or (o is not None and q["v"] >= o - tol(o)): continue
            if c0 is None: R, c, lb, ub, I = gen(t, sd); c0 = 1
            x = [F(round(a)) if abs(a - round(a)) < 1e-5 or i else fr(a) for a, i in zip(q["x"], I)]
            if t == "i":  # 狙った型: 連続列は等式 (初めの行) で上から順に決まるので、分数で決め直す (1e-5 の丸めでは等式が崩れる)
                for u, a, b in R:
                    if a == b: j = max(j for j, p in enumerate(u) if p); x[j] = sum(fr(p) * y for i, (p, y) in enumerate(zip(u, x)) if p and i != j)
            eb = max([F(0)] + [fr(a) - y for a, y in zip(lb, x) if a > -INF] + [y - fr(b) for b, y in zip(ub, x) if b < INF]); er = F(0)
            for u, a, b in R:
                s = sum(fr(p) * y for p, y in zip(u, x) if p); er = max(er, fr(a) - s if a > -INF else 0, s - fr(b) if b < INF else 0)
            z = float(sum(fr(p) * y for p, y in zip(c, x))); better = o is None or z < o - tol(o); g = "誤答・厳密" if better and eb <= 0 and er <= 0 else "誤答・行の丸め" if better and eb <= 0 and er <= 1e-9 else "端" if better else None
            if g: T[sd, t, th].append((["誤答・厳密", "誤答・行の丸め", "端"].index(g), g, k, z, float(eb), float(er), o))
for (sd, t, th), L in sorted(T.items()):
    b = min(L); C[t, th, b[1]] += 1
    if len(sys.argv) > 3: print(t, sd, th + "T", b[1], "版", b[6], "良い解", b[3], b[2], f"境界の破れ {b[4]:.1e} 行 {b[5]:.1e}")
print(ver, dict(C))
