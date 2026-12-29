"""強制行の中に範囲のごく狭い列がある小さい問題 (3〜4 行、整数 2〜3 列 + 連続 2〜3 列)。範囲は 1e-12〜1e-6 (直に与えるか、等式から縮む)、係数は 1e-9〜1e4。
整数は全列挙、連続は有理数の頂点の全列挙で厳密な最適値を出す。厳密に実行可能な点は許容の中でも実行可能なので、
誤答 = それがあるのに「実行不能」、または厳密な最適値より悪い値を「最適」と返す (相対・絶対 1e-6 を越える)。good = 厳密な値より良い (小さい係数の行の許容の漏れ)
使い方: python3 forcefuzz.py 種の数 [始め] [スレッド]"""
import sys, random, itertools
from fractions import Fraction as F
from enomoto_solver import Model
inf = float('inf')
def gen(s):
    r = random.Random(s); lg = lambda a, b: r.uniform(1, 9.9) * 10.0 ** r.randint(a, b) if r.random() < .7 else 10.0 ** r.randint(a, b)
    c = r.randint(1, 9); u1 = r.choice([1, 2, 5, 7]); U = float(r.choice([10, 100, 1000, 10 ** 4, 10 ** 5, 10 ** 5, 10 ** 6])) * r.choice([1, 1, 2, 5]); e = lg(-9, -4); K = lg(0, 3); d = lg(-9, 3); k = float(r.choice([1, 2, 4, 5, 1000]))
    # 列: 0 = 整数の費用の列、1 = 大きい連続、2 = 狭い連続、3 = 0-1、(4 = もう 1 つの狭い連続)
    w = r.choice([1.0, 1.0, 10.0, lg(-12, -7), lg(-12, -7)]); lo = [0.0, 0.0, 0.0, 0.0]; up = [float(u1), U * r.choice([1.0, 10.0]), w, 1.0]; it = [True, False, False, True]; ob = [-float(r.randint(1, 5)), 0.0, r.choice([0.0, 0.0, 1.0, -1e-3]), float(r.choice([0, 0, 1, -1]))]
    sl = r.choice([0.0, 1e-6, 1e-3, 1e-2, .5]); R = [({1: 1.0, 0: -float(c)}, U - c * u1 - sl, inf), ({1: -e, 2: -K}, -e * U, -e * U)]
    q = r.random(); R.append(({2: d, 3: -k}, 0.0 if q < .5 or q > .8 else -inf, 0.0 if q < .8 else inf))
    if r.random() < .4:
        lo.append(0.0); up.append(lg(-12, -7)); it.append(False); ob.append(0.0); R[r.randrange(1, 3)][0][4] = r.choice([-1, 1]) * lg(-3, 2)
    if r.random() < .3: R.append(({0: 1.0, 3: float(r.randint(1, 3)), 2: lg(-6, 1)}, -inf, float(u1 + r.choice([0, 1, 3]))))
    if r.random() < .3:   # 向きを変える: x = up - y (範囲は同じ)
        j = 0; ob[j] = -ob[j]; R = [(({**a, j: -a[j]} if j in a else a), l - a.get(j, 0) * up[j], h - a.get(j, 0) * up[j]) for a, l, h in R]
    if r.random() < .3: j = 2; R = [(({**a, j: -a[j]} if j in a else a), l, h) for a, l, h in R]; lo[j], up[j] = -up[j], 0.0; ob[j] = -ob[j]
    R = [({j: -v for j, v in a.items()}, -h, -l) if r.random() < .4 else (a, l, h) for a, l, h in R]; r.shuffle(R)
    n = len(lo); p = list(range(n)); r.shuffle(p); inv = {j: i for i, j in enumerate(p)}; f = lambda v: [v[j] for j in p]
    return f(lo), f(up), f(ob), f(it), [({inv[j]: v for j, v in a.items()}, l, h) for a, l, h in R]
def solve(A, b):
    n = len(b); M = [list(x) + [y] for x, y in zip(A, b)]
    for i in range(n):
        k = next((k for k in range(i, n) if M[k][i] != 0), None)
        if k is None: return None
        M[i], M[k] = M[k], M[i]; q = M[i][i]; M[i] = [v / q for v in M[i]]
        for k in range(n):
            if k != i and M[k][i] != 0: z = M[k][i]; M[k] = [a - z * c for a, c in zip(M[k], M[i])]
    return [m[n] for m in M]
def truth(q):
    lo, up, ob, it, R = q; n = len(lo); I = [j for j in range(n) if it[j]]; C = [j for j in range(n) if not it[j]]; best = None
    RF = [({j: F(v) for j, v in a.items()}, None if l == -inf else F(l), None if h == inf else F(h)) for a, l, h in R]; O = [F(v) for v in ob]
    for xi in itertools.product(*[range(int(lo[j]), int(up[j]) + 1) for j in I]):
        X = dict(zip(I, map(F, xi))); H = []     # (係数, 下限, 上限)
        for a, l, h in RF:
            t = sum(v * X[j] for j, v in a.items() if j in X); H.append(([a.get(j, F(0)) for j in C], None if l is None else l - t, None if h is None else h - t))
        for i, j in enumerate(C): H.append(([F(int(i == k)) for k in range(len(C))], F(lo[j]), F(up[j])))
        P = [(a, v) for a, l, h in H if any(a) for v in {l, h} - {None}]; E = [(a, l) for a, l, h in H if l is not None and l == h and any(a)]
        zi = sum(O[j] * X[j] for j in I)
        for cb in itertools.combinations(P, len(C)):
            y = solve([a for a, _ in cb], [v for _, v in cb])
            if y is None: continue
            z = zi + sum(O[j] * v for j, v in zip(C, y))
            if best is not None and z >= best: continue
            if all((l is None or t >= l) and (h is None or t <= h) for a, l, h in H for t in [sum(p * v for p, v in zip(a, y))]): best = z
    return best
def ours(q, th):
    lo, up, ob, it, R = q; m = Model(); x = [m.add_variable(int if i else float, l, u) for l, u, i in zip(lo, up, it)]; m.set_objective(sum(c * v for c, v in zip(ob, x)))
    for a, l, h in R:
        e = sum(v * x[j] for j, v in a.items())
        if l == h: m.add_constraint(e == l)
        else:
            if l > -inf: m.add_constraint(e >= l)
            if h < inf: m.add_constraint(e <= h)
    r = m.solve(threads=th, mip_rel_gap=1e-9, time_limit=20.0); return str(r.status).split('.')[-1].lower(), r.objective, [v.value for v in x] if r.objective is not None else None
def viol(q, x):
    """返した点の行の破れ ÷ 許容の契約 (1e-6 + 8ε Σ|a x|) の最大 (有理数)"""
    m = 0.0
    for a, l, h in q[4]:
        t = sum(F(v) * F(x[j]) for j, v in a.items()); b = max(F(l) - t if l > -inf else 0, t - F(h) if h < inf else 0); m = max(m, float(b) / (1e-6 + 8 * 2.0 ** -52 * sum(abs(v * x[j]) for j, v in a.items())))
    return m
if __name__ == '__main__':
    N = int(sys.argv[1]); a = int(sys.argv[2]) if len(sys.argv) > 2 else 0; th = int(sys.argv[3]) if len(sys.argv) > 3 else 1; C = dict(bad_inf=0, bad_val=0, good=0, other=0, infeasible=0, ok=0, viol=0); E = {}
    for s in range(a, a + N):
        q = gen(s); t = truth(q); st, o, x = ours(q, th)
        if t is None: k = 'infeasible' if 'infeasible' in st else 'good'
        elif 'infeasible' in st: k = 'bad_inf'
        elif 'optimal' not in st: k = 'other'
        else: k = 'bad_val' if o > float(t) + 1e-6 * (1 + abs(float(t))) else 'good' if o < float(t) - 1e-6 * (1 + abs(float(t))) else 'ok'
        C[k] += 1
        if 'optimal' in st and viol(q, x) > 1.0: C['viol'] += 1; E.setdefault('viol', []).append(s)
        if k not in ('ok', 'infeasible'): E.setdefault(k, []).append(s)
    print('結果', C, {k: v[:12] for k, v in E.items()})
