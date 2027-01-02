"""netcut.py の照合: 点 3〜5 の網 (品種 1〜3、辺ごとに両向きの流れ、容量の行 Σ 流れ ≤ C + Σ u x、段は 0-1 で高々 1 つか一般の整数)、
需要の行は等式か不等式。元と行を足した形を HiGHS で解いて最適値を比べる。負の対照: 足した行の右辺を 1.5 倍にすると違いが出ること。
python3 netcut_fuzz.py 始めの種 件数"""
import sys, random
from netcut import *


def gen(r):
    nv = r.randint(3, 5); E = [(a, b) for a in range(nv) for b in range(a + 1, nv) if r.random() < .7]
    if len(E) < 2: E = [(0, 1), (1, 2)]
    K = r.randint(1, 3); c = []; lb = []; ub = []; I = []; rows = []
    def col(o, u, i): c.append(float(o)); lb.append(0.); ub.append(float(u)); I.append(i); return len(c) - 1
    gub = r.random() < .6; U = sorted(r.sample([1, 2, 3, 5, 7, 11], r.randint(1, 3))); eq = r.random() < .7
    f = {(k, e, s): col(r.randint(0, 2), INF, False) for k in range(K) for e in range(len(E)) for s in (0, 1)}
    x = {(e, i): col(r.randint(1, 9), 1 if gub else r.randint(1, 3), True) for e in range(len(E)) for i in range(len(U))}
    C = [r.choice([0, 0, 0, 1]) for _ in E]
    for e in range(len(E)):
        rows.append(([(f[k, e, s], 1.) for k in range(K) for s in (0, 1)] + [(x[e, i], -float(u)) for i, u in enumerate(U)], -INF, float(C[e])))
        if gub and len(U) > 1: rows.append(([(x[e, i], 1.) for i in range(len(U))], -INF, 1.))
    for k in range(K):
        s0, t0 = r.sample(range(nv), 2); d = r.randint(1, 8)
        for v in range(nv):
            t = [(f[k, e, s], (1. if (E[e][1] if s == 0 else E[e][0]) == v else -1.)) for e in range(len(E)) for s in (0, 1) if v in E[e]]
            if not t: continue
            b = d if v == t0 else -d if v == s0 else 0
            rows.append((t, float(b), float(b) if eq or b == 0 else INF))
    R = [i for i, (t, _, _) in enumerate(rows) for _ in t]; Cc = [a for t, _, _ in rows for a, _ in t]; V = [b for t, _, _ in rows for _, b in t]
    return dict(A=sp.csc_matrix((V, (R, Cc)), shape=(len(rows), len(c))), c=np.array(c), lb=np.array(lb), ub=np.array(ub), rl=np.array([a[1] for a in rows], float), ru=np.array([a[2] for a in rows], float), I=np.array(I), cn=[f'x{i}' for i in range(len(c))], rn=[f'r{i}' for i in range(len(rows))], off=0.)


def opt(m):
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('threads', 1); h.setOptionValue('mip_rel_gap', 0.); h.passModel(toh(m)); h.run()
    s = h.modelStatusToString(h.getModelStatus()); return (round(h.getInfo().objective_function_value, 5) if s == 'Optimal' else s)


a, n = int(sys.argv[1]), int(sys.argv[2]); hit = bad = up = neg = 0
for k in range(a, a + n):
    r = random.Random(k); m = gen(r); p = opt(m)
    if not isinstance(p, float): continue
    w = run(m, r.choice([0, 4]), False, r.choice([2, 10 ** 9]), 5, log=lambda *_: None)
    if not w: continue
    hit += 1; q = opt(w)
    if p != q: bad += 1; print('食い違い', k, p, q, flush=True)
    up += w['info']['lp1'] > w['info']['lp0'] + 1e-6
    v = dict(w); z = np.array([str(t).startswith('zc') for t in w['rn']]); v['rl'] = np.where(z, w['rl'] * 1.5, w['rl']); neg += opt(v) != p
print('種', a, '件', n, '当たり', hit, 'LP が上がる', up, '食い違い', bad, '負の対照で違い', neg)
