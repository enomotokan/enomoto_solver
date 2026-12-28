"""解を先に置いた big-M の小さな MIP の fuzz: python3 mip_fuzz_plant.py 件数 [開始シード] [--near [--scale=倍率]]
2 項の等式 (x = y、x + y = S)・big-M の切り替え (b = 1 なら x <= c、b = 0 なら x >= c、x <= U b、b = 1 なら x は端でない: M x + b <= M up)・0-1 列どうしの条件 (係数 1 と 1.1) を重ね、置いた解 x0 がどの行も満たすように右辺を選ぶ。
目的は x0 からの距離 (端にある整数列だけ、下限なら +(x - lo)、上限なら +(up - x)) なので、最適値は 0 と作る前から分かる (比べるソルバーが要らない)。
前処理の係数の縮め・代入の重なりで残った丸め誤差が 0-1 列を固定する誤りを狙う (tests/data/lp_bugs/bigm_mip_kumeu8.txt の形、analysis/kumeu_cut_20261228)。
--near: 見つかった 8 行の例の周り。S・下限・大 M (100〜1e5)・1.1 の係数・列の型を動かし、行をまれに落とし、同じ形を 1〜3 組つなぎ、無関係な行を 0〜4 本足す。--scale は大 M に掛ける (端数も付く)。
bad = 最適以外の状態か、値が 1e-5 を越える。発見法が x0 を先に見つけると隠れるので、前処理の中の発見法は切る (ENOMOTO_MIP_PRECHAIN=0、外から渡せばそちら)"""
import os, random, sys, time
os.environ.setdefault("ENOMOTO_MIP_PRECHAIN", "0")
from enomoto_solver import Model
def gen(seed):
    """(列 [(下限, 上限, 整数か)], 行 [({列: 係数}, 下, 上)], x0)"""
    g = random.Random(f"plant{seed}"); nx, nb = g.randint(2, 5), g.randint(3, 8); V, x0, R = [], [], []
    S = g.choice([170, 100, 1500, 57, 1000]); lo0 = g.choice([0, 0, 56, 10]); M0 = g.choice([999, 9999, 9999, 10 ** 4, 10 ** 5, 10 ** 6, 123457]); eps = g.choice([0.1, 0.1, 0.01, 0.5])
    for _ in range(nx):
        lo, up = (lo0, S) if g.random() < 0.6 else (0, S - lo0); V.append([lo, up, g.random() < 0.7]); x0.append(g.choice([lo, up, lo, up, g.randint(lo, up)]))
    for _ in range(nb): V.append([0, 1, True]); x0.append(g.randint(0, 1))
    X, B = list(range(nx)), list(range(nx, nx + nb)); inf = float("inf")
    for _ in range(g.randint(1, nx)):  # 2 項の等式でつなぐ (y の値と境界を x に合わせる)
        x, y = g.sample(X, 2)
        if g.random() < 0.5 and V[y][0] <= x0[x] <= V[y][1]: x0[y] = x0[x]; R.append(({x: 1, y: -1}, 0, 0, (x, y)))
        elif V[y][0] <= S - x0[x] <= V[y][1]: x0[y] = S - x0[x]; R.append(({x: 1, y: 1}, S, S, (x, y)))
    R = [(r, a, b) for r, a, b, _ in R if abs(sum(v * x0[j] for j, v in r.items()) - a) < 1e-9]
    for _ in range(g.randint(4, 14)):
        x, b, c = g.choice(X), *g.sample(B, 2); M = M0 if g.random() < 0.8 else g.choice([S, 1500, 114]); lo, up = V[x][:2]; k = g.randint(0, 8); v, z, w = x0[x], x0[b], x0[c]; M = max(M, S)
        if k == 0: t = g.choice([lo, v, up]) if not z else max(v, g.choice([lo, v])); R.append(({x: 1, b: M}, -inf, t + M))  # b = 1 → x <= t
        elif k == 1: t = min(v, g.choice([up, v])) if not z else g.choice([lo, v, up]); R.append(({x: 1, b: M}, t, inf))  # b = 0 → x >= t
        elif k == 2 and (z or v == 0): R.append(({x: 1, b: -M}, -inf, 0))
        elif k == 3 and (z or w): R.append(({b: 1, c: 1}, 1, inf))
        elif k == 4 and not (z and w): R.append(({b: 1, c: 1}, -inf, 1)) if g.random() < 0.5 else R.append(({b: 1 + eps, c: 1}, -inf, 2))
        elif k == 5 and z <= w: R.append(({b: 1, c: -1}, -inf, 0))
        elif k == 7 and V[x][2] and (not z or v < up): R.append(({x: M, b: 1}, -inf, M * up))  # b = 1 → x < up
        elif k == 8 and V[x][2] and (not z or v > lo): R.append(({x: M, b: -1}, M * lo, inf))
        elif k == 6: y = g.choice([a for a in X if a != x]); t = v - x0[y]; R.append(({x: 1, y: -1, b: M}, -inf, M + max(t, 0) if z else M + t) if g.random() < 0.5 else ({x: 1, y: -1, b: M}, min(t, 0) if not z else 0, inf))
    p = list(range(nx + nb)); g.shuffle(p); g.shuffle(R); return [V[j] for j in p], [({p.index(j): v for j, v in r.items()}, a, b) for r, a, b in R], [x0[j] for j in p]
SCALE = float(next((a[8:] for a in sys.argv if a.startswith("--scale=")), 1))
def near(seed):
    g = random.Random(f"near{seed}"); V, x0, R = [], [], []; inf = float("inf"); B = []
    def col(lo, up, i, v): V.append([lo, up, i]); x0.append(v); return len(V) - 1
    for _ in range(g.choice([1, 1, 2, 3])):
        S = g.choice([170, 100, 57, 1000, g.randint(20, 2000)]); lo = g.choice([0, 56, 10, g.randint(0, S - 1)]) % S; M = g.choice([9999, 999, 10000, 100000, g.randint(100, 100000)]); M = round(M * SCALE * (1 if SCALE == 1 else g.choice([1, 1.0, 0.37, 1.000001])), 6); M = max(M, S + 1); U = g.choice([1500, S - lo, M, 9999]); U = max(U, S - lo)
        e = g.choice([0.1, 0.1, 0.01, 0.5, 0.25]); it = [g.random() < 0.8 for _ in range(3)]; d = g.random() < 0.7; v = g.choice([lo, lo, g.randint(lo, S - 1)]) if d else S; c = int(not d); a = int(v < S) if g.random() < 0.9 else 1
        x, y, z = col(lo, S, it[0], v), col(lo, S, it[1], v), col(0, S - lo, it[2], S - v); a, c = col(0, 1, True, a), col(0, 1, True, c); d = B[0][1] if B and g.random() < 0.3 and x0[B[0][1]] == int(d) else col(0, 1, True, int(d)); B.append((a, d, c))
        rs = [({x: 1, y: -1}, 0, 0), ({x: 1, z: 1}, S, S), ({x: M, d: 1}, -inf, M * S), ({z: 1, d: -U}, -inf, 0), ({c: 1 + e, d: 1}, -inf, 2), ({c: 1, d: 1}, 1, inf), ({y: 1, a: M}, -inf, M + (v if x0[a] else lo)), ({y: 1, a: M}, S, inf)]
        R += [r for r in rs if g.random() < 0.96]
    b = [j for t in B for j in t]
    for _ in range(g.choice([0, 0, 2, 4])):
        p, q = g.sample(b, 2); R.append(({p: 1, q: 1}, 1, inf) if x0[p] or x0[q] else ({p: 1, q: 1}, -inf, 1)) if g.random() < 0.6 else R.append(({p: 1, q: -1}, -inf, 0) if x0[p] <= x0[q] else ({q: 1, p: -1}, -inf, 0))
    p = list(range(len(V))); g.shuffle(p); g.shuffle(R); return [V[j] for j in p], [({p.index(j): v for j, v in r.items()}, a, b) for r, a, b in R], [x0[j] for j in p]
def ours(q):
    V, R, x0 = q; m = Model(); x = [m.add_variable(int if i else float, lo, up) for lo, up, i in V]
    for r, a, b in R:
        e = sum(float(v) * x[j] for j, v in r.items())
        if a == b: m.add_constraint(e == a)
        else: m.add_constraint(e >= a) if a > -1e300 else m.add_constraint(e <= b)
    m.set_objective(sum(1.0 * x[j] - lo if x0[j] == lo else up - 1.0 * x[j] for j, (lo, up, i) in enumerate(V) if i and lo < up and x0[j] in (lo, up)) + 0.0 * x[0])
    s = m.solve(mip_rel_gap=0.0, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "1"))); return s.status, s.objective
if __name__ == "__main__":
    av = [a for a in sys.argv[1:] if a[0] != "-"]; make = near if "--near" in sys.argv else gen; N, st, bad, t0 = int(av[0]), int(av[1]) if len(av) > 1 else 0, 0, time.time()
    for sd in range(st, st + N):
        q = make(sd); assert all(a - 1e-9 <= sum(v * q[2][j] for j, v in r.items()) <= b + 1e-9 for r, a, b in q[1]), sd
        s, o = ours(q)
        if s != "optimal" or abs(o) > 1e-5: bad += 1; print("bad seed", sd, s, o, flush=True)
    print(f"bad {bad} of {N} time {time.time() - t0:.1f}"); sys.exit(bad > 0)
