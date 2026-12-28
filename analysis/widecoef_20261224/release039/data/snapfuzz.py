"""小さい整数の問題 (2〜4 列、2〜4 行) で、1 つの行が大きな係数で列を端に固定する形を作り、全部の点を数え上げた答えと比べる。
使い方: python3 snapfuzz.py 種の数 [始め] [スレッド]。種ごとに、係数 1e4〜1e7 (2 つの係数は等しい・1 違い・別)、行の向き、列の符号と平行移動、
行と列の並びを変える。誤答 = 解があるのに「実行不能」、または正しい最適値より悪い値を「最適」と返す。good = 正しい値より良い (行の許容の漏れ)"""
import sys, random, itertools
from enomoto_solver import Model
def gen(s):
    r = random.Random(s); n = r.choice([2, 2, 3, 4]); K = r.choice([1, 3, 1, 2, 5, 9]) * 10 ** r.randint(4, 6); K = min(K, 10 ** 7) if r.random() < .9 else 10 ** 7
    L = r.randint(0, 5); lo = [L] + [0] * (n - 1); up = [L + r.randint(1, 2)] + [r.choice([1, 1, 2]) for _ in range(n - 1)]
    K2 = r.choice([K, K - 1, K + 1, K * r.randint(2, 3), max(10000, K // 3)]); t = up[0]; j = r.randrange(1, n)
    a = [K] + [r.choice([0, 1, 1, -1, 2]) for _ in range(n - 1)]; a[j] = r.choice([1, 1, 2, -1]); rows = [(a, 'g', K * t + r.choice([0, 0, 0, 1, -1]))]
    b = [r.choice([1, 1, 2])] + [0] * (n - 1); b[j] = K2; rows.append((b, 'l', b[0] * t + r.choice([0, 0, 0, 1])))
    for _ in range(r.choice([0, 0, 1, 2])):
        c = [r.choice([0, 1, -1, 2, 3, K, -K2]) for _ in range(n)]; x = [r.randint(l, u) for l, u in zip(lo, up)]
        rows.append((c, r.choice('gle'), sum(p * q for p, q in zip(c, x)) + r.choice([0, 0, 1])))
    ob = [r.choice([0, 0, 1, -1, 2, -3]) for _ in range(n)]
    for i in range(n):          # 列の符号と平行移動
        d = r.choice([0, 0, 1, -2, 7]); neg = r.random() < .4; g = -1 if neg else 1     # x = g y + d
        lo[i], up[i] = sorted([g * (lo[i] - d), g * (up[i] - d)])
        for k, (c, q, h) in enumerate(rows): c[i], h = c[i] * g, h - c[i] * d; rows[k] = (c, q, h)
        ob[i] *= g
    rows = [([-v for v in c], {'g': 'l', 'l': 'g', 'e': 'e'}[q], -h) if r.random() < .5 else (c, q, h) for c, q, h in rows]; r.shuffle(rows)
    p = list(range(n)); r.shuffle(p); f = lambda v: [v[i] for i in p]
    return n, f(lo), f(up), f(ob), [(f(c), q, h) for c, q, h in rows]
def truth(q):
    n, lo, up, ob, R = q; best = None
    for x in itertools.product(*[range(l, u + 1) for l, u in zip(lo, up)]):
        if all((lambda a: a >= h if s == 'g' else a <= h if s == 'l' else a == h)(sum(p * v for p, v in zip(c, x))) for c, s, h in R):
            z = sum(p * v for p, v in zip(ob, x)); best = z if best is None else min(best, z)
    return best
def ours(q, th):
    n, lo, up, ob, R = q; m = Model(); x = [m.add_variable(int, l, u) for l, u in zip(lo, up)]; m.set_objective(sum(float(c) * v for c, v in zip(ob, x)))
    for c, s, h in R:
        if not any(c):
            if not ((s == 'g' and 0 >= h) or (s == 'l' and 0 <= h) or (s == 'e' and h == 0)): return 'infeasible', None
            continue
        e = sum(float(p) * v for p, v in zip(c, x) if p); m.add_constraint(e >= h if s == 'g' else e <= h if s == 'l' else e == h)
    r = m.solve(threads=th); return str(r.status).split('.')[-1].lower(), r.objective
if __name__ == '__main__':
    N = int(sys.argv[1]); a = int(sys.argv[2]) if len(sys.argv) > 2 else 0; th = int(sys.argv[3]) if len(sys.argv) > 3 else 1; C = dict(bad_inf=0, bad_val=0, good=0, other=0, infeasible=0, ok=0); E = {}
    for s in range(a, a + N):
        q = gen(s); t = truth(q); st, o = ours(q, th)
        if t is None: k = 'infeasible' if 'infeasible' in st else 'good'
        elif 'infeasible' in st: k = 'bad_inf'
        elif 'optimal' not in st: k = 'other'
        else: k = 'bad_val' if o > t + 1e-6 else 'good' if o < t - 1e-6 else 'ok'
        C[k] += 1
        if k not in ('ok', 'infeasible'): E.setdefault(k, []).append(s)
    print('結果', C, {k: v[:8] for k, v in E.items()})
