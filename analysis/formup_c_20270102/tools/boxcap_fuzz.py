"""boxcap.py の照合: 品物 3〜5・軸 1〜3 の乱数の問題を、元と足した形で HiGHS で解いて最適値を比べる。
終わりの列の有無、目的 (重みつきの開始・最後の終わり)、出発の時刻、余分な離し幅を混ぜる。負の対照: 容量を 0.7 倍にした版で違いが出ること。
python3 boxcap_fuzz.py 始めの種 件数"""
import sys, random
from boxcap import *
import boxcap


def gen(r):
    n = r.randint(3, 5); k = r.choice([0, 1, 1, 2, 2]); L = [r.randint(3, 8) for _ in range(k)]; M = 200.
    c = []; lb = []; ub = []; I = []; rows = []
    def col(o, l, u, i): c.append(float(o)); lb.append(float(l)); ub.append(float(u)); I.append(i); return len(c) - 1
    mode = r.randint(0, 2); end = r.random() < .5; rel = r.random() < .4
    q = [r.randint(1, 5) for _ in range(n)]; sz = [[r.randint(1, l) for l in L] for _ in range(n)]; ss = r.randint(0, 2)
    s = [col(r.randint(1, 6) if mode < 2 and not end else 0, ss + (r.randint(0, 3) if rel else 0), INF, r.random() < .3) for _ in range(n)]
    e = [col(r.randint(1, 6) if mode < 2 else 0, 0, INF, False) for _ in range(n)] if end else None
    if end: rows += [([(s[i], -1.), (e[i], 1.)], q[i], INF) for i in range(n)]
    gap = r.choice([0, 0, 1]) if end else 0
    x = [[col(0, 1, 1 + L[a] - sz[i][a], True) for a in range(k)] for i in range(n)]
    if mode == 2:
        z = col(1, 0, INF, False)
        rows += [([(z, 1.), (e[i] if end else s[i], -1.)], 0 if end else q[i], INF) for i in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            bs = []
            for u, v in ((i, j), (j, i)):
                b = col(0, 0, 1, True); bs.append(b); f, d = (e[u], gap) if end else (s[u], q[u]); rows.append(([(f, 1.), (s[v], -1.), (b, M)], -INF, M - d))
                for a in range(k): b = col(0, 0, 1, True); bs.append(b); rows.append(([(x[u][a], 1.), (x[v][a], -1.), (b, M)], -INF, M - sz[u][a]))
            rows.append(([(b, 1.) for b in bs], 1., INF))
    R = [i for i, (t, _, _) in enumerate(rows) for _ in t]; C = [a for t, _, _ in rows for a, _ in t]; V = [b for t, _, _ in rows for _, b in t]
    return dict(A=sp.csc_matrix((V, (R, C)), shape=(len(rows), len(c))), c=np.array(c), lb=np.array(lb), ub=np.array(ub), rl=np.array([a[1] for a in rows], float), ru=np.array([a[2] for a in rows], float), I=np.array(I), cn=[f'x{i}' for i in range(len(c))], rn=[f'r{i}' for i in range(len(rows))], off=0.)


def opt(m):
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('threads', 1); h.setOptionValue('mip_rel_gap', 0.); h.passModel(toh(m)); h.run()
    s = h.modelStatusToString(h.getModelStatus()); return (round(h.getInfo().objective_function_value, 5) if s == 'Optimal' else s)


a, n = int(sys.argv[1]), int(sys.argv[2]); hit = bad = up = neg = 0
for k in range(a, a + n):
    r = random.Random(k); m = gen(r); w = build(m, r.choice([None, 2, 5]), log=lambda *_: None)
    if not w: continue
    hit += 1; p, q = opt(m), opt(w)
    if p != q: bad += 1; print('食い違い', k, p, q, flush=True)
    up += lp(w)[0] > lp(m)[0] + 1e-6
    v = dict(w); v['ru'] = np.where(np.array([str(t).startswith('zr') for t in w['rn']]) & (w['rl'] == -INF), .7, w['ru']); neg += opt(v) != p
print('種', a, '件', n, '当たり', hit, 'LP が上がる', up, '食い違い', bad, '負の対照で違い', neg)
