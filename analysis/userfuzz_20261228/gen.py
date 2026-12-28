"""普通の利用者が書きそうな小さい MIP の生成器。gen(seed, perm=0) → (型, lo, up, c, it, rows, rlo, rup) (いつも最小化)。
型は意味のあるモデル 10 種。big-M はきれいな値 (100・1000・1e5 など) と 9999・1500 のような値、または上限から計算した値。
費用は整数か小数 2 桁。1 割は約束を厳しくして実行不能になりやすく、2% は費用の符号で非有界になりうる。perm != 0 は行と列の並べ替え。"""
import random
inf = float("inf")
MS = [100, 200, 500, 999, 1000, 1500, 2000, 5000, 9999, 10000, 50000, 99999, 100000]
class B:
    def __init__(s, g):
        s.g = g; s.lo, s.up, s.c, s.it, s.rows, s.rlo, s.rup = [], [], [], [], [], [], []
        s.dec = g.random() < .6; s.M0 = float(g.choice(MS)); s.mode = g.randrange(3); s.eqc = g.random() < .35
    def v(s, lo=0.0, up=inf, it=False, c=0.0):
        s.lo.append(float(lo)); s.up.append(float(up)); s.it.append(it); s.c.append(float(c)); return len(s.lo) - 1
    def b(s, c=0.0): return s.v(0, 1, True, c)
    def cost(s, a, b): return round(s.g.uniform(a, b), 2) if s.dec else float(s.g.randint(int(a), max(int(b), int(a) + 1)))
    def q(s, a, b): return float(s.g.randint(a, b)) if s.g.random() < .75 else round(s.g.uniform(a, b), s.g.choice([1, 2]))
    def row(s, t, lo, up):
        d = {}
        for j, a in t: d[j] = d.get(j, 0.0) + a
        r = [(j, a) for j, a in d.items() if a]
        if r: s.rows.append(r); s.rlo.append(float(lo)); s.rup.append(float(up))
    def le(s, t, u): s.row(t, -inf, u)
    def ge(s, t, l): s.row(t, l, inf)
    def eq(s, t, r): s.row(t, r, r)
    def M(s, need):
        """need 以上の big-M: 決めた値・その場の値・ちょうど・切り上げ"""
        k = s.mode if s.g.random() < .8 else s.g.randrange(3)
        if k == 0 and s.M0 >= need: return s.M0
        if k == 1: return float(need)
        L = [m for m in MS if m >= need]
        return float(s.g.choice(L)) if L else float(need) * 10
    def neg(s, y):
        """1 - y の列 (y + z = 1 で結ぶ)"""
        z = s.b(); s.eq([(y, 1), (z, 1)], 1); return z
    def on(s, t, u, y, need):
        """y = 1 なら Σt <= u。M は (Σt の最大) - u 以上。書き方は 2 通り"""
        m = s.M(max(1.0, need))
        if s.eqc and s.g.random() < .5: s.le(t + [(s.neg(y), -m)], u)
        else: s.le(t + [(y, m)], u + m)
def facility(s):
    g = s.g; F, C = g.randint(2, 5), g.randint(2, 6); d = [s.q(5, 60) for _ in range(C)]; T = sum(d); one = g.random() < .4; cap = g.random() < .7
    y = [s.b(s.cost(50, 900)) for _ in range(F)]
    x = [[s.v(0, 1 if one or g.random() < .5 else inf, one, s.cost(1, 40) * (d[k] if one or g.random() < .3 else 1)) for k in range(C)] for _ in range(F)]
    for k in range(C): (s.eq if g.random() < .7 else s.ge)([(x[i][k], 1) for i in range(F)], 1)
    for i in range(F):
        if cap: s.le([(x[i][k], d[k]) for k in range(C)] + [(y[i], -s.q(int(T * .4) + 1, int(T * 1.3) + 2))], 0)
        if not cap or g.random() < .5:
            if g.random() < .5: s.le([(x[i][k], 1) for k in range(C)] + [(y[i], -s.M(C))], 0)
            else:
                for k in range(C): s.le([(x[i][k], 1), (y[i], -1)], 0)
    if g.random() < .4: s.le([(i, 1) for i in y], g.randint(1, F))
def flow(s):
    g = s.g; n = g.randint(4, 6); A = [(i, j) for i in range(n) for j in range(n) if i != j and g.random() < .45][:14] or [(0, 1)]
    for i in range(n - 1):
        if (i, i + 1) not in A and g.random() < .9: A.append((i, i + 1))
    D = s.q(5, 80); dem = [0.0] * n; dem[0] = D; k = g.randint(1, 2); r = D
    for t in range(k): a = r if t == k - 1 else float(int(r / 2)); dem[n - 1 - t] -= a; r -= a
    out = [[] for _ in range(n)]; integ = g.random() < .4
    for i, j in A:
        u = inf if g.random() < .6 else s.q(int(D / 2) + 1, int(D * 1.5) + 2)
        f = s.v(0, u, integ and D == int(D), s.cost(0, 15)); y = s.b(s.cost(5, 300)); out[i].append((f, 1)); out[j].append((f, -1))
        s.le([(f, 1), (y, -s.M(D))], 0)
        if g.random() < .15: s.ge([(f, 1), (y, -float(int(D / 4) + 1))], 0)
    for i in range(n): s.eq(out[i], dem[i])
def lot(s):
    g = s.g; T = g.randint(3, 6); P = g.randint(1, 2); back = g.random() < .3; X = [[] for _ in range(T)]
    for p in range(P):
        d = [s.q(0, 90) if g.random() < .85 else 0.0 for _ in range(T)]; tot = sum(d); I0 = s.q(0, 30) if g.random() < .4 else 0.0; h = s.cost(0, 5); st = s.cost(30, 600); integ = g.random() < .4
        I = B0 = yp = None
        for t in range(T):
            x = s.v(0, inf, integ, s.cost(0, 12)); y = s.b(st); In = s.v(0, inf, False, h); Bn = s.v(0, 0 if t == T - 1 else inf, False, h * 4 + 1) if back else None
            r = [(x, 1), (In, -1)] + ([(I, 1)] if t else []) + ([(Bn, 1)] if back else []) + ([(B0, -1)] if back and t else [])
            s.eq(r, d[t] - (I0 if t == 0 else 0)); s.le([(x, 1), (y, -s.M(max(tot, 1)))], 0)
            if g.random() < .3: s.ge([(x, 1), (y, -s.q(5, 40))], 0)
            if g.random() < .2 and t: z = s.b(s.cost(10, 100)); s.le([(y, 1), (yp, -1), (z, -1)], 0)
            I, B0, yp = In, Bn, y; X[t] += [(x, s.q(1, 4)), (y, s.q(0, 20))]
    if g.random() < .6:
        for t in range(T): s.le(X[t], s.q(60 * P, 260 * P))
def gap(s):
    g = s.g; A, J = g.randint(2, 4), g.randint(3, 7); w = [[s.q(3, 25) for _ in range(J)] for _ in range(A)]
    x = [[s.b(s.cost(5, 60)) for _ in range(J)] for _ in range(A)]
    for j in range(J): (s.eq if g.random() < .8 else s.ge)([(x[a][j], 1) for a in range(A)], 1)
    for a in range(A):
        r = [(x[a][j], w[a][j]) for j in range(J)]; T = sum(w[a])
        if g.random() < .4: r.append((s.v(0, inf if g.random() < .5 else s.q(5, 30), g.random() < .3, s.cost(2, 30)), -1))
        cap = s.q(int(T / A), int(T / A * 1.8) + 2)
        if g.random() < .5: y = s.b(s.cost(20, 200)); r.append((y, -cap)); s.le(r, 0); s.le([(x[a][j], 1) for j in range(J)] + [(y, -s.M(J))], 0)
        else: s.le(r, cap)
    if g.random() < .3:
        m = s.v(0, inf, False, s.cost(1, 10))
        for a in range(A): s.le([(x[a][j], w[a][j]) for j in range(J)] + [(m, -1)], 0)
def sched(s):
    g = s.g; n = g.randint(3, 5); p = [s.q(1, 40) for _ in range(n)]; rel = [s.q(0, 60) if g.random() < .5 else 0.0 for _ in range(n)]; H = sum(p) + max(rel) + 100; integ = g.random() < .5 and all(v == int(v) for v in p + rel)
    up = g.random() < .5; obj = g.randrange(3); S = [s.v(rel[i], float(int(H)) if up else inf, integ, s.cost(1, 9) if obj == 0 else 0) for i in range(n)]
    if obj == 1:
        C = s.v(0, inf, False, 1)
        for i in range(n): s.le([(S[i], 1), (C, -1)], -p[i])
    if obj == 2:
        for i in range(n): t = s.v(0, inf, False, s.cost(1, 9)); late = s.b(s.cost(0, 50)); due = s.q(10, 120); s.le([(S[i], 1), (t, -1)], due - p[i]); s.le([(t, 1), (late, -s.M(H))], 0)
    for i in range(n):
        for j in range(i + 1, n):
            if g.random() < .1: s.le([(S[i], 1), (S[j], -1)], -p[i]); continue
            y = s.b(); su = s.q(0, 5) if g.random() < .3 else 0.0; m = s.M(H)
            s.le([(S[i], 1), (S[j], -1), (y, m)], m - p[i] - su)
            if s.eqc: s.le([(S[j], 1), (S[i], -1), (s.neg(y), m)], m - p[j] - su)
            else: s.le([(S[j], 1), (S[i], -1), (y, -m)], -p[j] - su)
def product(s):
    g = s.g; n = g.randint(2, 6); R = g.randint(1, 4); x = []; ub = []
    for i in range(n):
        u = s.q(20, 300); ub.append(u); integ = g.random() < .5; a = s.v(0, float(int(u)) if g.random() < .5 else inf, integ, -s.cost(1, 50)); x.append(a)
        if g.random() < .8: y = s.b(s.cost(0, 900)); s.le([(a, 1), (y, -s.M(u))], 0); (s.ge([(a, 1), (y, -float(int(u / 4) + 1))], 0) if g.random() < .6 else None)
        else: s.le([(a, 1)], u)
        if g.random() < .3:  # 量を越えたら割増し
            e = s.v(0, inf, False, s.cost(1, 20)); s.le([(a, 1), (e, -1)], float(int(u / 2)))
    for _ in range(R): w = [s.q(1, 9) for _ in range(n)]; T = sum(a * b for a, b in zip(w, ub)); s.le([(x[i], w[i]) for i in range(n) if g.random() < .8] or [(x[0], 1)], s.q(int(T * .3) + 1, int(T * .8) + 2))
    if n >= 3 and g.random() < .6:  # 二択の約束
        y = s.b(); a, b = g.sample(range(n), 2); L = s.q(5, 50)
        s.on([(x[a], 1), (x[b], 1)], L, y, ub[a] + ub[b]); s.on([(x[a], -1), (x[b], -1)], -L - 10, s.neg(y) if s.eqc else y, L + 10) if s.eqc else s.ge([(x[a], 1), (x[b], 1), (y, s.M(L + 10))], L + 10)
def choice(s):
    """二択 (x + y = 1) でつながる整数と連続: 下限のある整数、一方を選ぶと量が決まる"""
    g = s.g; n = g.randint(2, 5); q = []; m0 = s.M0
    for i in range(n):
        lo = float(g.randint(0, 90)) if g.random() < .6 else 0.0; up = lo + g.randint(10, 200); a = s.v(lo, up, g.random() < .7, s.cost(-9, 9)); y = s.b(s.cost(-40, 60)); z = s.neg(y); q.append((a, lo, up, y, z))
        mid = float(g.randint(int(lo), int(up))); m = s.M(up)
        k = g.randrange(4)
        if k in (0, 3): s.le([(a, 1), (y, m)], mid + m)
        if k in (1, 3): s.ge([(a, 1), (z, m)], mid)
        if k == 2: b = s.v(0, inf if g.random() < .5 else up, g.random() < .3, s.cost(-9, 9)); s.eq([(a, 1), (b, 1)], up); s.le([(b, 1), (z, -m)], 0)
        if g.random() < .4: w = s.v(0, float(g.randint(20, 200)), True, s.cost(-5, 5)); s.ge([(a, 1), (w, m)] if g.random() < .5 else [(a, 1), (w, 1), (y, m)], float(int(up)))
    for i in range(n - 1):
        k = g.randrange(5); a, b = q[i], q[i + 1]
        if k == 0: s.eq([(a[3], 1), (b[4], -1)], 0)
        elif k == 1: s.le([(a[3], 1), (b[3], 1)], 1)
        elif k == 2: s.ge([(a[4], 1), (b[3], 1)], 1)
        elif k == 3: s.ge([(a[0], 1), (b[0], 1)], s.q(int(a[1] + b[1]), int(a[2] + b[2]) - 1))
        else: s.eq([(a[0], 1), (b[0], -1)], float(g.randint(-10, 10))) if a[1] - b[2] < -10 and a[2] - b[1] > 10 else None
    s.le([(a[0], s.q(1, 5)) for a in q], s.q(int(sum(a[1] for a in q) * 3) + 20, int(sum(a[2] for a in q) * 3) + 40))
def cover(s):
    g = s.g; n, m = g.randint(5, 12), g.randint(4, 10); big = g.random() < .5; x = [s.v(0, g.randint(2, 20) if big else 1, True, s.cost(1, 60)) for _ in range(n)]
    for _ in range(m): t = [(j, s.q(1, 9) if big else 1.0) for j in g.sample(range(n), g.randint(2, min(n, 5)))]; s.ge(t, s.q(3, 40) if big else 1)
    for _ in range(g.randint(0, 3)):  # 使うなら固定費・使うなら最低数
        j = g.randrange(n); y = s.b(s.cost(5, 90)); s.le([(x[j], 1), (y, -s.M(20))], 0); (s.ge([(x[j], 1), (y, -1)], 0) if g.random() < .5 else None)
    if g.random() < .4: s.le([(j, 1) for j in x], g.randint(2, n + 5))
def staff(s):
    g = s.g; D = g.choice([5, 7]); L = g.randint(2, 5); need = [float(g.randint(2, 25)) for _ in range(D)]; x = [s.v(0, inf, True, s.cost(50, 150)) for _ in range(D)]; ot = g.random() < .5
    for d in range(D):
        t = [(x[(d - k) % D], 1) for k in range(L)]
        if ot: o = s.v(0, s.q(1, 10), g.random() < .4, s.cost(20, 200)); t.append((o, 1)); (s.le([(o, 1), (s.b(s.cost(5, 80)), -s.M(10))], 0) if g.random() < .5 else None)
        s.ge(t, need[d])
    s.le([(j, 1) for j in x], float(g.randint(int(max(need)), int(sum(need)))))
def unit(s):
    g = s.g; U, T = g.randint(2, 3), g.randint(2, 4); cap = [s.q(40, 200) for _ in range(U)]; mn = [float(int(c * g.uniform(.1, .5))) for c in cap]; P = [[] for _ in range(T)]; m0 = s.M(max(cap))
    for u in range(U):
        c, f, su = s.cost(5, 60), s.cost(20, 500), s.cost(10, 800); yp = pp = None
        for t in range(T):
            p = s.v(0, cap[u] if g.random() < .3 else inf, False, c); y = s.b(f); s.le([(p, 1), (y, -cap[u])], 0); s.ge([(p, 1), (y, -mn[u])], 0); P[t].append((p, 1))
            if t:
                z = s.b(su); s.ge([(z, 1), (y, -1), (yp, 1)], 0)
                if g.random() < .4: R = s.q(int(mn[u]) + 1, int(cap[u]) + 1); s.le([(p, 1), (pp, -1), (z, -m0)], R)
            yp, pp = y, p
    for t in range(T):
        d = s.q(20, int(sum(cap) * .95)); t_ = P[t] + ([(s.v(0, inf, False, s.cost(300, 999)), 1)] if g.random() < .4 else []); (s.eq if g.random() < .6 else s.ge)(t_, d)
def times(s):
    """時刻の窓つきの訪問・配船 (kumeu8 の仕組みを利用者の言葉で): 整数の時刻 (下限がずれている)、残り時間 = 締切 - 時刻 の等式、選んだら時刻を決める big-M、積み荷 <= 容量 × 台数"""
    g = s.g; n = g.randint(1, 4); M = s.M0 if s.M0 >= 300 else 9999.0; L = []; cap = float(g.choice([100, 114, 500, 1000, 1500, 2500])); co = lambda: g.choice([1.0, 1.0, 1.0, 1.1, 1.5, 0.5, 2.0, round(g.uniform(.1, 3), 1), round(g.uniform(.1, 3), 2)])
    for i in range(n):
        a, b = float(g.randint(0, 120)), 0.0; b = a + g.randint(20, 200); it = g.random() < .8
        t = s.v(a, b, it, s.cost(-9, 9)); y = s.b(s.cost(-60, 60)); z = y; r = t; k = g.randrange(4)
        if k == 0: z = s.neg(y)
        elif k == 1: z = s.b(s.cost(-9, 9)); s.eq([(y, 1), (z, -1)], 0)
        if g.random() < .7: r = s.v(0, b - a if g.random() < .5 else (b if g.random() < .5 else inf), g.random() < .8, s.cost(-9, 9)); e = co() if g.random() < .3 else 1.0; s.eq([(t, 1), (r, e)], b)
        for _ in range(g.randint(1, 3)):
            k = g.randrange(6); w = g.choice([y, z])
            if k == 0: s.le([(t, 1), (w, M)], a + M)
            elif k == 1: s.ge([(t, 1), (w, M)], b)
            elif k == 2: s.le([(t, 1), (w, M)], b * M if g.random() < .3 else b + M)
            elif k == 3: s.le([(r, 1), (w, -M)], 0)
            elif k == 4: s.le([(t, co()), (r, co()), (w, M)], M + b)
            else: s.ge([(t, 1), (w, -M)], b - M)
        q = s.v(0, float(g.randint(20, 200)), g.random() < .7, s.cost(-5, 9)); v = s.v(0, 1 if g.random() < .7 else 5, True, s.cost(0, 40)); s.le([(q, 1), (v, -cap)], 0)
        if g.random() < .6: s.ge([(q, co()), (r, co())], s.q(5, 60))
        if g.random() < .5: s.ge([(v, 1), (w, co())], g.choice([0.5, 1.0, 1.0, -2.0, 2.0]))
        L.append((t, r, y, z, q, v, a, b))
    for i in range(n - 1):
        p, u = L[i], L[i + 1]; k = g.randrange(5)
        if k == 0: s.le([(p[0], 1), (u[0], -1), (p[2], M)], M - s.q(0, 30))
        elif k == 1: s.eq([(p[3], 1), (u[2], 1)], 1)
        elif k == 2: s.ge([(p[2], 1), (u[3], 1)], 1)
        elif k == 3: s.eq([(p[1], 1), (u[1], 1), (s.v(0, inf, False, s.cost(0, 5)), 1)], s.q(int(p[7]), int(p[7] + u[7])))
        else: s.ge([(p[4], co()), (u[4], co()), (p[5], M)], s.q(5, 90))
    s.le([(x[4], 1) for x in L], s.q(20, 150 * n))
def joint(s):
    """2〜3 個の小さなモデルを、二択の列の約束と共通の資源でつないだもの"""
    g = s.g; H = []
    for f in g.sample([facility, lot, sched, product, choice, unit, times, times], g.randint(2, 3)): a = len(s.lo); f(s); H.append((a, len(s.lo)))
    B_ = [[j for j in range(a, b) if s.it[j] and s.up[j] == 1] for a, b in H]; X = [[j for j in range(a, b) if not (s.it[j] and s.up[j] == 1)] for a, b in H]
    for i in range(len(H) - 1):
        if B_[i] and B_[i + 1]:
            p, q = g.choice(B_[i]), g.choice(B_[i + 1]); k = g.randrange(4)
            if k == 0: s.eq([(p, 1), (q, -1)], 0)
            elif k == 1: s.eq([(p, 1), (q, 1)], 1)
            else: s.row([(p, 1), (q, -1 if k == 2 else 1)], -inf if k == 2 else 1, 0 if k == 2 else inf)
        if X[i] and B_[i + 1] and g.random() < .5: s.le([(g.choice(X[i]), 1), (g.choice(B_[i + 1]), -s.M(500))], 0)
KIND = [facility, flow, lot, gap, sched, product, choice, cover, staff, unit]
KIND2 = [times, times, joint, choice]  # 種 1000 万から
def gen(seed, perm=0):
    g = random.Random(seed * 7919 + 13); K = KIND2 if seed >= 10**7 else KIND; f = K[seed % len(K)]; s = B(g); f(s); n = len(s.lo); r = g.random()
    if r < .05:  # 約束を厳しくする (多くは実行不能)
        i = g.randrange(len(s.rows)); k = g.uniform(1.2, 3)
        if s.rup[i] < inf and s.rlo[i] == -inf: s.rup[i] = float(int(s.rup[i] / k - 1))
        elif s.rlo[i] > -inf and s.rup[i] == inf: s.rlo[i] = float(int(s.rlo[i] * k + 1))
    elif r < .10: s.le([(j, 1) for j in g.sample(range(n), min(n, 4))], float(g.randint(0, 3)))
    elif r < .12: j = g.randrange(n); s.c[j] = -abs(s.c[j]) - 1
    if g.random() < .1: K = g.choice([-1, 1]) * float(g.randint(1, 5)); s.c = [c + (K if g.random() < .2 else 0) for c in s.c]
    lp = [s.lo, s.up, s.c, s.it, s.rows, s.rlo, s.rup]
    if perm:
        h = random.Random(seed * 31 + perm); P = list(range(n)); h.shuffle(P); Q = list(range(len(s.rows))); h.shuffle(Q); inv = {j: k for k, j in enumerate(P)}
        lp = [[s.lo[j] for j in P], [s.up[j] for j in P], [s.c[j] for j in P], [s.it[j] for j in P], [], [s.rlo[i] for i in Q], [s.rup[i] for i in Q]]
        for i in Q: t = [(inv[j], a) for j, a in s.rows[i]]; h.shuffle(t); lp[4].append(t)
    return (f.__name__, *lp)
if __name__ == "__main__":
    import collections
    L = [gen(k) for k in range(3000)]; n = sorted(len(x[1]) for x in L); m = sorted(len(x[5]) for x in L)
    print("列", n[0], n[1500], n[-1], "行", m[0], m[1500], m[-1])
    a = [abs(v) for x in L for r in x[5] for _, v in r]; print("係数", min(a), max(a), collections.Counter(v for v in a if v >= 100).most_common(6))
