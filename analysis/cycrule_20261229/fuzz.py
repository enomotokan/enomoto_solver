"""全列挙との突き合わせ: python fuzz.py 件数 始めの種 スレッド [形]。札は環境変数のまま渡す。形: small (文字を全部並べ、v は最長路で厳密に決める)・ring (hang10035 型の整数の輪)
1 件ずつ求解し、最適値・実行不能かが全列挙と違えば bad。v には費用を付けない形と、v_k の下限に効く費用を付ける形を混ぜる (費用があるときは最長路の最小の点が最適)"""
import itertools, os, random, sys, time
from math import inf
from enomoto_solver import Model
N, S0, TH = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]); KIND = sys.argv[4] if len(sys.argv) > 4 else "small"

def gen(seed):
    """節点 n、文字 b 個 (0-1 と幅 2〜3 の整数)、辺 (i, j, 長さ d0 + Σ c l)。v ∈ [0, H]"""
    g = random.Random(seed); n = g.randint(2, 5); nb = g.randint(3, 9); U = [1] * nb
    if g.random() < 0.25: U[-1] = g.randint(2, 3)
    H = g.choice([5, 20, 1000, 100000]); frac = g.random() < 0.25; iv = g.random() < 0.6 and not frac; E = []
    for _ in range(g.randint(n, 4 * n)):
        i, j = g.sample(range(n), 2); k = g.choice([0, 1, 1, 1, 1, 2]); L = g.sample(range(nb), k); d = g.randint(1, 4) if g.random() < 0.8 else -g.randint(0, 3)
        if frac: d = round(d * g.uniform(0.1, 1.3), 3)
        if k == 0: d = min(d, -g.randint(0, 2)) if g.random() < 0.9 else d
        M = H + abs(d) if g.random() < 0.7 else g.randint(1, 8)
        co, base = {}, float(d)
        for l in L:
            if g.random() < 0.7: co[l] = float(M); base -= M * U[l]   # l が上限で効く
            else: co[l] = -float(M)                                    # l = 0 で効く
        E.append((i, j, base, co, g.choice([1.0, 1.0, 1.0, 2.0, 0.5, 3.0]), g.random() < 0.3))
    rows = []
    for _ in range(g.randint(1, 4)):
        xs = g.sample(range(nb), g.randint(2, min(5, nb))); rows.append(({x: float(g.randint(1, 3)) for x in xs}, *( (1.0, inf) if g.random() < 0.6 else (-inf, float(g.randint(2, 6))))))
    c = [float(g.randint(-9, 5)) for _ in range(nb)]; cv = [0.0] * n
    if g.random() < 0.4: cv = [float(g.choice([0, 0, 1, 2])) for _ in range(n)]
    return n, U, H, iv, E, rows, c, cv

def brute(n, U, H, iv, E, rows, c, cv):
    best = inf
    for x in itertools.product(*[range(u + 1) for u in U]):
        z = sum(a * b for a, b in zip(c, x))
        if z >= best - 1e-9 or any(not (lo - 1e-9 <= sum(a * x[j] for j, a in r.items()) <= up + 1e-9) for r, lo, up in rows): continue
        ls = [(i, j, b + sum(a * x[l] for l, a in co.items())) for i, j, b, co, *_ in E]; v = [0.0] * n
        for _ in range(n + 1):
            ch = False
            for i, j, d in ls:
                t = v[i] + d
                if t > v[j] + 1e-9: v[j] = t; ch = True
            if not ch: break
        else: continue
        if max(v) > H + 1e-9: continue
        best = min(best, z + sum(a * b for a, b in zip(cv, v)))
    return best

def solve(q, seed):
    n, U, H, iv, E, rows, c, cv = q; M = Model(); x = [M.add_variable(int, 0, u) for u in U]; v = [M.add_variable(int if iv else float, 0, H) for _ in range(n)]
    M.set_objective(sum(a * b for a, b in zip(c + cv, x + v) if a) + 0 * x[0])
    for i, j, b, co, a, ge in E:
        e = a * v[j] - a * v[i] - sum(a * w * x[l] for l, w in co.items())
        M.add_constraint(e >= a * b) if ge else M.add_constraint(-1 * e <= -a * b)
    for r, lo, up in rows:
        e = sum(a * x[j] for j, a in r.items()); M.add_constraint(e >= lo) if lo > -inf else M.add_constraint(e <= up)
    s = M.solve(mip_rel_gap=1e-9, threads=TH, log=False, time_limit=60)
    return str(s.status).lower(), s.objective

bad = opt = infe = other = 0; t0 = time.time(); slow = (0, 0)
if KIND == "ring":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from ring import gen as rg, brute as rb, solve as rs
for s in range(S0, S0 + N):
    t = time.time()
    if KIND == "ring": q = rg(s); z = rb(q); st, o = rs(q, TH)
    else: q = gen(s); z = brute(*q); st, o = solve(q, s)
    slow = max(slow, (time.time() - t, s))
    if "optimal" in st: opt += 1; ok = z < inf and abs(o - z) <= 1e-5 * (1 + abs(z))
    elif "infeas" in st: infe += 1; ok = z == inf
    else: other += 1; ok = True
    if not ok: bad += 1; print("BAD", s, st, o, "enum", z, flush=True)
print(f"kind {KIND} th {TH} seeds {S0}..{S0+N-1} optimal {opt} infeasible {infe} other {other} bad {bad} {time.time()-t0:.0f}s slowest {slow[0]:.1f}s seed {slow[1]}")
