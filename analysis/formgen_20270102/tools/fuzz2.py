"""G2 の照合: 点のつり合い・段の容量 (高々 1 つ・一般の整数)・品種・在庫を混ぜた乱数の問題で、足しても HiGHS の最適値が変わらず、最適解で行が成り立つか (費用を 3 通り)。
python3 fuzz2.py 種の始め 件数 [bad]"""
import sys, random
from try1 import *; from fuzz1 import mip; from g2 import G2
def prob(r):
    V = r.randint(2, 4); C = r.randint(1, 2); L = []; lb = []; ub = []; I = []; R = []; c = []
    def col(l, u, i, k): lb.append(l); ub.append(u); I.append(i); c.append(float(k)); return len(c) - 1
    bal = collections.defaultdict(dict); E = [(a, b) for a in range(V) for b in range(a + 1, V) if r.random() < .8] or [(0, 1)]
    for a, b in E:
        F = {}
        for k in range(C):
            f = col(0. if r.random() < .9 else 1., INF if r.random() < .6 else float(r.randint(4, 12)), False, r.randint(0, 3)); g = col(0., INF, False, r.randint(0, 3)) if r.random() < .6 else None; F[f] = 1.
            bal[a, k][f] = -1.; bal[b, k][f] = 1.
            if g is not None: F[g] = 1.; bal[a, k][g] = 1.; bal[b, k][g] = -1.
        u = sorted(r.sample([1, 2, 3, 4, 5, 7, 11, 20], r.randint(1, 3))); z = [col(0., 1. if r.random() < .8 else float(r.randint(2, 3)), True, r.randint(2, 20)) for _ in u]; s = r.choice([1., 1., -1., 2.])
        row = {**{f: s * a for f, a in F.items()}, **{j: -s * q for j, q in zip(z, u)}}; d = s * r.choice([0, 0, 0, 1]); R.append((row, -INF, d) if s > 0 else (row, d, INF))
        if len(z) > 1 and r.random() < .6: R.append(({j: 1. for j in z}, -INF, 1.))
    for (a, k), d in bal.items():
        d = dict(d); q = float(r.randint(-5, 9)) if r.random() < .8 else 0.
        if r.random() < .6: d[col(0., INF, False, r.randint(20, 60))] = 1.      # 不足
        if r.random() < .5: d[col(0., INF, False, 0)] = -1.                     # 余り
        R.append((d, q, q if r.random() < .6 else INF))
    n = len(c); M = np.zeros((len(R), n))
    for i, (w, _, _) in enumerate(R):
        for j, a in w.items(): M[i, j] = a
    return dict(A=sp.csc_matrix(M), c=np.array(c), lb=np.array(lb), ub=np.array(ub), rl=np.array([a for _, a, _ in R], float), ru=np.array([a for _, _, a in R], float), I=np.array(I), cn=[f"c{j}" for j in range(n)], rn=[f"r{i}" for i in range(len(R))], off=0., sense=highspy.ObjSense.kMinimize)
a, k = int(sys.argv[1]), int(sys.argv[2]); bad = "bad" in sys.argv; st = collections.Counter(); t0 = time.time()
for sd in range(a, a + k):
    if time.time() - t0 > 50: break
    r = random.Random(sd); m = prob(r); st['件'] += 1; h = quiet(); q = dict(m); q['I'] = np.zeros(len(m['c']), bool); h.passModel(toh(q)); h.run()
    if h.getModelStatus() != highspy.HighsModelStatus.kOptimal: st['LP なし'] += 1; continue
    G = G2(m); rows = []; z0 = h.getInfo().objective_function_value
    for _ in range(8):
        C = [e for e in G.cuts(np.array(h.getSolution().col_value), time.time() + 5)]
        if not C: break
        for w, b, _ in C: j = sorted(w); b += .1 * abs(b) if bad else 0.; rows.append((w, b)); h.addRow(b, INF, len(j), np.array(j, np.int32), np.array([w[i] for i in j], float))
        h.run()
        if h.getModelStatus() != highspy.HighsModelStatus.kOptimal: break
    if not rows: continue
    st['当たり'] += 1; st['行'] += len(rows); st['LP 上がる'] += h.getInfo().objective_function_value > z0 + 1e-6; n = len(m['c']); M = dict(m); M['A'] = sp.vstack([m['A'], sp.csr_matrix(([w[j] for w, _ in rows for j in w], ([i for i, (w, _) in enumerate(rows) for _ in w], [j for w, _ in rows for j in w])), shape=(len(rows), n))]).tocsc(); M['rl'] = np.r_[m['rl'], [b for _, b in rows]]; M['ru'] = np.r_[m['ru'], np.full(len(rows), INF)]; M['rn'] = None
    for t in range(3):
        c = m['c'] if t == 0 else np.array([float(r.randint(0, 20)) for _ in range(n)]); m['c'] = c; M['c'] = c; s0, v0, x0 = mip(m); s1, v1, _ = mip(M)
        if s0 != s1 or s0 == 'Optimal' and abs(v0 - v1) > 1e-5 * max(1, abs(v0)): st['違い'] += 1; bad or print(sd, t, s0, v0, s1, v1, flush=True); break
        if s0 == 'Optimal' and any(b - sum(a * x0[j] for j, a in w.items()) > 1e-5 * max(1, abs(b)) for w, b in rows): st['点の破れ'] += 1
print(dict(st), {k: v for k, v in G.stat.items()}, round(time.time() - t0, 1))
