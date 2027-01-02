"""(既定では LCG が根の前に閉じるので、前処理と根の前の LCG を切って根まで届かせる。既定のままなら環境変数 DEEP=0)
手の形を必ず含む乱数の小問題で、切・入 (既定の解き方) と HiGHS の最適値を比べる: python3 fuzz.py 件数 開始種 [文字,文字...]
環境変数は読み込み時に固定されるので、文字ごとに子プロセスで解く。1 つの子が全件を続けて解く。"""
import json, os, subprocess, sys
import numpy as np
INF = float("inf")


def gen_k(seed):
    """固定費の網: 点 2〜5、枝の容量の段 1〜3 (1〜40)、需要、一般の整数の段、枝 2 本で 1 つの上限、行の向きは半々"""
    r = np.random.default_rng(seed)
    while True:
        V = int(r.integers(2, 6)); E = [(a, b) for a in range(V) for b in range(V) if a != b and r.random() < .7]
        if E: break
    L = int(r.integers(1, 4)); ne = len(E); n = ne * (1 + L); up = [INF] * ne + [1.] * (ne * L); it = [bool(r.random() < .3)] * ne + [True] * (ne * L); rows, lo, hi = [], [], []
    def add(d, l, u):
        if r.random() < .5: d, l, u = {j: -v for j, v in d.items()}, -u, -l
        rows.append(sorted(d.items())); lo.append(l); hi.append(u)
    rows_raw = []
    for e in range(ne):
        d = {e: float(r.choice([1, 1, 2, .3]))}
        if r.random() < .2 and e + 1 < ne: d[e + 1] = 1.
        for k in range(L):
            d[ne + e * L + k] = -float(r.integers(1, 41))
            if r.random() < .2: up[ne + e * L + k] = 3.
        rows_raw.append(dict(d)); add(d, -INF, 0.)
        if L > 1 and r.random() < .5: add({ne + e * L + k: 1. for k in range(L)}, -INF, 1.)
    # 9 割は決め打ちの流れが通る需要にする
    cap = [sum(-v * (r.random() < .6) for j, v in rows_raw[e].items() if v < 0) for e in range(ne)]; fl = [float(np.floor(c * r.random())) for c in cap]; plant = r.random() < .9
    for v in range(V):
        d = {}
        for e, (a, b) in enumerate(E):
            if b == v: d[e] = 1.
            if a == v: d[e] = -1.
        if d: q = sum(fl[e] * (b == v) - fl[e] * (a == v) for e, (a, b) in enumerate(E)) - float(r.integers(0, 3) * (r.random() < .5)) if plant else float(r.integers(-15, 12)); add(d, q if q > 0 or r.random() < .8 else q - 5, INF)
    c = [float(x) for x in r.integers(0, 3, ne)] + [float(x) for x in r.integers(1, 30, ne * L)]
    return [0.] * n, up, c, it, rows, lo, hi


def gen_p(seed):
    """選びの組と積: 組 1〜3 (大きさ 2〜4)、x (0-1 か、0-1 の列で抑えた連続。半分は等しい 2 列で書く)、積の大 M (抜けあり・上の行なしあり) と値の並び、x を立てさせる被覆の行"""
    r = np.random.default_rng(seed); lo, up, c, it, rows, rl, ru = [], [], [], [], [], [], []
    def col(l, u, k, i): lo.append(l); up.append(u); c.append(float(k)); it.append(bool(i)); return len(lo) - 1
    def add(d, l, u):
        if r.random() < .5: d, l, u = {j: -v for j, v in d.items()}, -u, -l
        rows.append(sorted(d.items())); rl.append(float(l)); ru.append(float(u))
    G = []
    for _ in range(int(r.integers(1, 4))):
        z = [col(0., 1., r.integers(-3, 6), True) for _ in range(int(r.integers(2, 5)))]; add({j: 1. for j in z}, 1., 1.); G.append(z)
    X = []
    for _ in range(int(r.integers(2, 6))):
        if r.random() < .5: x = col(0., 1., r.integers(0, 4), True)
        else: x = col(0., INF, r.integers(0, 4), False); y = col(0., 1., r.integers(0, 6), True); add({x: 1., y: -1.}, -INF, 0.)
        t = x
        if r.random() < .4: t = col(0., INF, 0., False); add({x: 1., t: -1.}, 0., 0.)
        X.append((x, t))
    for x, t in X:
        for z in G:
            if r.random() < .3: continue
            u = lambda: t if r.random() < .5 else x
            if r.random() < .4 and it[x]:
                a = r.integers(-2, 7, len(z)).astype(float); U = max(a.max(), 0.) + r.integers(0, 2); q = max(U + r.integers(-1, 3), 1.); w = col(0., INF, r.integers(1, 9), False)
                if U > 0: add({w: 1., u(): -float(q), **{k: -v for k, v in zip(z, a) if v}}, -float(U), INF)
            else:
                a = float(r.integers(1, 4)); full = r.random() < .5; le = r.random() < .7
                for k in z:
                    if not full and r.random() < .3: continue
                    w = col(0., INF, r.integers(-2, 9), False) if le else col(0., INF, r.integers(0, 9), False); add({w: 1., u(): -a, k: -a}, -a, INF)
                    if le: add({w: 1., u(): -a}, -INF, 0.); add({w: 1., k: -a}, -INF, 0.)
    for _ in range(int(r.integers(1, 4))): J = r.choice(len(X), int(r.integers(2, min(len(X), 4) + 1)), replace=False); add({X[j][0]: 1. for j in J}, float(r.choice([.5, 1., 1., 1.5])), INF)
    return lo, up, c, it, rows, rl, ru


def gen_n(seed):
    """「1 の数が 0 か 2」の点 (presgap_20270102/tools/gencheck.py の genB) を 2〜5 個、列を共有させてつなぐ"""
    r = np.random.default_rng(seed); n = int(r.integers(8, 22)); rows, rl, ru = [], [], []
    def add(d, l, u):
        s = float(r.choice([1., -1., 2.])); d = {j: v * s for j, v in d.items()}; l, u = (l * s, u * s) if s > 0 else (u * s, l * s); rows.append(sorted(d.items())); rl.append(l); ru.append(u)
    for _ in range(int(r.integers(2, 6))):
        L = [int(j) for j in r.choice(n, int(r.integers(3, 8)), replace=False)]; k = len(L); col, comp = r.integers(0, 2, k), r.integers(0, 2, k); add({j: 1. for j in L}, -INF, 2.); bad = r.random() < .2
        e = {(a, b) for a in range(k) for b in range(a) if comp[a] == comp[b] and col[a] != col[b] and r.random() < .9}; ok = lambda a, b: (max(a, b), min(a, b)) in e
        for a in range(k):
            for b in range(a):
                if not ok(a, b) and not (bad and r.random() < .15):
                    K = [a, b]
                    for q in range(k):
                        if q not in K and all(not ok(q, d) for d in K) and r.random() < .5: K.append(q)
                    add({L[j]: 1. for j in K}, -INF, 1.)
            T = [t for t in range(k) if t != a and (ok(a, t) or r.random() < .2) and r.random() > (.1 if bad else .03)]
            if T: add({L[a]: 1., **{L[t]: -1. for t in T}}, -INF, 0.)
    for _ in range(int(r.integers(0, 3))): J = r.choice(n, 3, replace=False); add({int(j): 1. for j in J}, 1., INF)
    return [0.] * n, [1.] * n, [float(x) for x in r.integers(-9, 6, n)], [True] * n, rows, rl, ru


def gen_m(seed):
    """gencheck.py の genA (和 = 1 を割る等式 2 本、枠の等式、整数か連続の f の大 M) を 1〜3 組、f どうしをつなぐ行つき"""
    r = np.random.default_rng(seed); up, c, it, rows, rl, ru, F = [], [], [], [], [], [], []
    def col(u, k, i): up.append(float(u)); c.append(float(k)); it.append(bool(i)); return len(up) - 1
    def add(d, l, u): rows.append(sorted(d.items())); rl.append(float(l)); ru.append(float(u))
    for _ in range(int(r.integers(1, 4))):
        k = int(r.integers(3, 7)); q = int(r.integers(1, k)); p1, p2 = int(r.integers(1, 5)), int(r.integers(1, 5)); T = int(r.integers(4, 15))
        K, P, Q = ([col(1, r.integers(-4, 6), True) for _ in range(s)] for s in (k, p1 + p2, int(r.integers(2, 5)))); f = col(T, r.integers(-3, 4), r.random() < .6); F.append((f, T))
        add({j: 1. for j in K}, 1. if r.random() < .7 else -INF, 1.)
        for N, S in ((K[:q], P[:p1]), (K[q:], P[p1:])): s = float(r.choice([1., -1.])); iq = r.random() < .2; add({**{j: s for j in S}, **{j: -s for j in N}}, -INF if iq and s > 0 else 0., INF if iq and s < 0 else 0.)
        add({**{j: 1. for j in P}, **{j: -1. for j in Q}}, 0., 0.); g = (lambda v: float(v)) if it[f] else (lambda v: float(v) * .7)
        for j in P:
            if r.random() < .9: a = g(r.integers(0, T + 1)); M = a + int(r.integers(0, 3)) * (r.random() < .5); s = float(r.choice([1., 2., -1.])); add({f: s, j: -s * M}, *((s * (a - M), INF) if s > 0 else (-INF, s * (a - M)))) if M else None
        for j in Q:
            if r.random() < .9: b = g(r.integers(0, T + 1)); M = T - b + int(r.integers(0, 3)) * (r.random() < .5); add({f: 1., j: M}, -INF, b + M) if M else None
    for (a, s), (b, t) in zip(F, F[1:]): add({a: 1., b: float(r.choice([1., -1.]))}, -INF, float(r.integers(2, 10)))
    return [0.] * len(up), up, c, it, rows, rl, ru


def gen_h(seed):
    """選びの組 2〜4 (ちょうど 1 つ・高々 1 つ、1 − z の文字まじり) と、組ごとに外の列 2 本 (0-1 と連続、または連続 2 本、列は組の間で共有) の大 M・表の行。半分は traininstance の型 (y_2 ≈ v_k y_1)"""
    r = np.random.default_rng(seed); up, c, it, rows, rl, ru = [], [], [], [], [], []
    def col(u, k, i): up.append(float(u)); c.append(float(k)); it.append(bool(i)); return len(up) - 1
    def add(d, l, u):
        if r.random() < .5: d, l, u = {j: -v for j, v in d.items()}, -u, -l
        rows.append(sorted(d.items())); rl.append(float(l)); ru.append(float(u))
    Y = [col(r.integers(3, 20), r.integers(-4, 5), r.random() < .2) for _ in range(int(r.integers(2, 5)))]; B = [col(1, r.integers(-3, 4), True) for _ in range(2)]
    for _ in range(int(r.integers(2, 5))):
        k = int(r.integers(2, 7)); z = [col(1, r.integers(-3, 7), True) for _ in range(k)]; ng = [r.random() < .5 for _ in z] if r.random() < .2 else [False] * k; eq = r.random() < .7
        add({j: -1. if g else 1. for j, g in zip(z, ng)}, 1. - sum(ng) if eq else -INF, 1. - sum(ng))
        y = [int(j) for j in r.choice(Y, 2, replace=False)]
        if r.random() < .3: y[0] = B[int(r.integers(2))]
        H = []
        for q in range(k):
            if r.random() < .5: v = float(r.integers(1, 5)) / float(r.integers(1, 3)); H += [(q, (-v, 1.), 0.), (q, (v, -1.), -float(r.integers(0, 2)))]
            else: H += [(q, tuple(float(v) for v in r.integers(-3, 4, 2)), None) for _ in range(int(r.integers(0, 3)))]
        for q, a, d in H:
            bm = sum(min(0., v * up[j]) for v, j in zip(a, y)); d = bm + float(r.integers(0, 9)) if d is None else d; b0 = bm - float(r.integers(0, 2))
            if not any(a) or d <= b0: continue
            add({**{j: v for j, v in zip(y, a) if v}, z[q]: (d - b0) if ng[q] else (b0 - d)}, d if ng[q] else b0, INF)
    for _ in range(int(r.integers(0, 3))): J = r.choice(len(up), 3, replace=False); add({int(j): float(r.integers(1, 4)) for j in J}, float(r.integers(1, 5)), INF)
    return [0.] * len(up), up, c, it, rows, rl, ru


def gen_l(seed):
    """品種 1〜3 × 期 2〜6 の生産計画: 段取り・在庫・品切れ (文字の抜けあり)、期ごとに高々 1 品種、品切れの期の数の上限、終わりの行どうしをつなぐ行。需要 0・負の費用・列の倍率つき"""
    r = np.random.default_rng(seed); up, c, it, rows, rl, ru = [], [], [], [], [], []; K, N, L = int(r.integers(1, 4)), int(r.integers(2, 7)), int(r.integers(0, 4)); Y = {}
    def col(u, k, i): up.append(float(u)); c.append(float(k)); it.append(bool(i)); return len(up) - 1
    def add(d, l, u):
        s = float(r.choice([1., -1., 2.])); d = {j: v * s for j, v in d.items()}; l, u = (l * s, u * s) if s > 0 else (u * s, l * s); rows.append(sorted(d.items())); rl.append(float(l)); ru.append(float(u))
    for k in range(K):
        d = r.integers(0, 9, N) * (r.random(N) < .8); M = float(d.sum() + r.integers(0, 3)) * (1. if r.random() < .9 else .6); bal = [{} for _ in range(N)]; Z = []
        def arc(ends, cost, lit, fix):
            g = float(r.choice([1., 1., 2.])); j = col(INF, cost * g, False)
            for i, a in ends: bal[i][j] = a * g
            if lit: y = col(1, fix, True); neg = r.random() < .15; add({j: g, y: M if neg else -M}, -INF, M if neg else 0.); return y, neg
        for t in range(N):
            if r.random() < .9:
                l = arc([(t, 1.)], r.integers(-1, 5), r.random() < .9, r.integers(0, 40))
                if l and not l[1]: Y.setdefault(t, []).append(l[0])
            if t + 1 < N:
                h = int(r.integers(-1, 5)); arc([(t, -1.), (t + 1, 1.)], h, r.random() < .15, r.integers(0, 9))
                if r.random() < .8:
                    l = arc([(t, 1.), (t + 1, -1.)], r.integers(max(0, -h), 6), r.random() < .8, 0)
                    if l and not l[1]: Z.append(l[0])
        for b, q in zip(bal, d):
            if b: add(b, q, q)
        if Z: add({j: 1. for j in Z}, -INF, L)
    for y in Y.values():
        if len(y) > 1: add({j: 1. for j in y}, -INF, 1.)
    return [0.] * len(up), up, c, it, rows, rl, ru


def gen_f(seed):
    """線につながった等式の行 (一般形): 容量つきの入り口・出口・両向きのつなぎ・決まった量の入り口・同じ符号で 2 行に出る列・2 本の線に出る列・線をまたぐ行 (formup_a の chain_chk.py を広げた形)"""
    r = np.random.default_rng(seed); up, c, it, rows, rl, ru = [], [], [], [], [], []; old = []
    def col(k, u, i): up.append(float(u)); c.append(float(k)); it.append(bool(i)); return len(up) - 1
    def add(d, l, u):
        s = float(r.choice([1., -1., 2.])); d = {j: v * s for j, v in d.items()}; l, u = (l * s, u * s) if s > 0 else (u * s, l * s); rows.append(sorted(d.items())); rl.append(float(l)); ru.append(float(u))
    def sw(j, fix, big):
        M = float(r.choice([big, r.integers(3, 12)])); add(*(({j: 1., col(fix, 1, True): -M}, -INF, 0.) if r.random() < .8 else ({j: 1., col(-fix, 1, True): M}, -INF, M)))
    X = []
    for line in range(1 + int(r.random() < .4)):
        T = int(r.integers(2, 7)); d = r.integers(0, 8, T).astype(float); d[r.integers(T)] += 1; big = d.sum() + 5; eq = [{} for _ in range(T)]; mine = []
        if r.random() < .3: d[r.integers(T)] = -float(r.integers(1, 4))
        for t in range(T):
            for _ in range(int(r.integers(0, 3)) if r.random() < .3 else 1):
                z = col(r.integers(-1, 5), INF if r.random() < .7 else r.integers(2, 20), False); eq[t][z] = float(r.choice([1, 1, 2])); mine.append(z); X.append(z)
                if r.random() < .85: sw(z, r.integers(0, 20), big)
            if r.random() < .2: o = col(r.integers(-3, 3), r.integers(1, 6), False); eq[t][o] = -1.; mine.append(o)
        bl = r.random() < .6
        for t in range(T - 1):
            for on, a, b in ((1, t, t + 1), (bl, t + 1, t)):
                if on:
                    s = col(r.integers(0, 4), INF if r.random() < .8 else r.integers(2, 12), False); eq[a][s] = -1.; eq[b][s] = 1.; mine.append(s)
                    if r.random() < .3: sw(s, r.integers(0, 8), big)
        if r.random() < .1: a, b = r.choice(T, 2, replace=False); z = col(r.integers(0, 5), 9, False); eq[a][z] = 1.; eq[b][z] = float(r.choice([1, -1]))
        if old and r.random() < .6:
            for z in r.choice(old, int(r.integers(1, 3)), replace=False): eq[int(r.integers(T))][int(z)] = float(r.choice([1, 1, -1]))
        old = mine
        for t in range(T):
            if eq[t]: add(eq[t], d[t], d[t])
    if len(X) > 1 and r.random() < .5: add({j: 1. for j in X if r.random() < .7} or {X[0]: 1.}, -INF, r.integers(5, 40))
    return [0.] * len(up), up, c, it, rows, rl, ru


def gen_r(seed):
    """芯の緩和: 値段つきの 0-1・整数・連続の列の行と、費用 0 の 0-1 列 (切り替え) が出る行。切り替えはゆるい大 M から効く形まで"""
    r = np.random.default_rng(seed); n, z, y = int(r.integers(4, 9)), int(r.integers(1, 5)), int(r.integers(0, 4)); N = n + z + y; rows, rl, ru = [], [], []
    c = [float(r.integers(-9, 4)) for _ in range(n)] + [0.] * z + [float(r.integers(-3, 3)) for _ in range(y)]; up = [float(r.choice([1, 1, 1, 3])) for _ in range(n)] + [1.] * z + [float(r.integers(2, 9)) for _ in range(y)]; it = [True] * (n + z) + [False] * y; P = [*range(n), *range(n + z, N)]
    def add(d, u):
        if d: s = float(r.choice([1., -1.])); rows.append(sorted((j, s * v) for j, v in d.items())); rl.append(-INF if s > 0 else -u); ru.append(u if s > 0 else INF)
    for _ in range(int(r.integers(1, 5))): d = {j: float(r.integers(1, 6)) for j in P if r.random() < .6}; add(d, float(int(sum(v * up[j] for j, v in d.items()) * r.uniform(.3, .8))) + .5)
    for k in range(n, n + z):
        for side in (0, 1):
            for _ in range(int(r.integers(1, 3))):
                d = {j: float(r.integers(1, 5)) for j in P if r.random() < .3}; t = sum(v * up[j] for j, v in d.items())
                if d: u = float(int(t * r.uniform(.5, .9))); M = (t - u) * float(r.choice([1, 2, 2])); add(d | {k: M if side else -M}, u + (M if side else 0.))
    for _ in range(int(r.integers(0, 2))):
        d = {j: float(r.integers(1, 5)) for j in P if r.random() < .35}; t = sum(v * up[j] for j, v in d.items()); k = n + int(r.integers(z)); M = float(int(t * r.uniform(.3, 1.1)))
        add(d | {k: M if r.random() < .5 else -M}, t if r.random() < .5 else float(int(t * .7)))
    if z > 1 and r.random() < .5: add({n + j: 1. for j in range(z)}, float(r.integers(1, z)))
    return [0.] * N, up, c, it, rows, rl, ru


def gen_t(seed):
    """app1-2 の型: 重み w (和 1) の下で、組ごとに「本命の得点が最小」なら 1 の列 (目的に良い)、ほかの候補の印 (費用 0)、印どうしの行。両向き (1 − x) と費用の符号・列の倍率つき"""
    r = np.random.default_rng(seed); W = int(r.integers(2, 5)); up, c, it, rows, rl, ru = [1.] * W, [float(v) for v in r.integers(-1, 2, W)], [False] * W, [], [], []; X = []
    def col(u, k, i): up.append(float(u)); c.append(float(k)); it.append(bool(i)); return len(up) - 1
    def add(d, l, u):
        s = float(r.choice([1., -1., 2.])); d = {j: v * s for j, v in d.items() if v}; l, u = (l * s, u * s) if s > 0 else (u * s, l * s); rows.append(sorted(d.items())); rl.append(float(l)); ru.append(float(u))
    add({j: 1. for j in range(W)}, 1., 1.)
    for _ in range(int(r.integers(3, 9))):
        K = int(r.integers(2, 5)); a = r.integers(0, 10, (K, W)).astype(float); u = col(9, 0, False); neg = r.random() < .4; M = float(r.integers(9, 15)); S = []
        x = col(1, r.integers(1, 9) * (1 if neg else -1), True); X.append((x, neg))
        for k in range(K):
            z, g = (x, neg) if k == 0 else (col(1, 0, True), False)
            # 文字が 1 なら a_k w <= u、いつも a_k w >= u
            add({**{j: a[k, j] for j in range(W)}, u: -1., z: -M if g else M}, -INF, 0. if g else M); add({**{j: a[k, j] for j in range(W)}, u: -1.}, 0., INF); S.append((z, g))
        add({z: -1. if g else 1. for z, g in S}, 1. - sum(g for _, g in S), INF)
    for _ in range(int(r.integers(0, 3))): J = r.choice(len(X), 2, replace=False); q = [X[int(j)] for j in J]; add({x: -1. if n else 1. for x, n in q}, -INF, 1. - sum(n for _, n in q))
    return [0.] * len(up), up, c, it, rows, rl, ru


def gen_c(seed):
    """多品種の網の設計: 点 3〜6、品種 1〜3、枝の容量の段 1〜3 (0-1 で高々 1 つ、または上限 1〜3 の整数)、両向き、需要の等式・不等式、行の向きと倍率"""
    r = np.random.default_rng(seed); V, Q, L = int(r.integers(3, 7)), int(r.integers(1, 4)), int(r.integers(1, 4)); up, c, it, rows, rl, ru = [], [], [], [], [], []
    def col(u, k, i): up.append(float(u)); c.append(float(k)); it.append(bool(i)); return len(up) - 1
    def add(d, l, u):
        s = float(r.choice([1., -1., 2.])); d = {j: v * s for j, v in d.items()}; l, u = (l * s, u * s) if s > 0 else (u * s, l * s); rows.append(sorted(d.items())); rl.append(float(l)); ru.append(float(u))
    E = [(a, b) for a in range(V) for b in range(a) if r.random() < .8]; one = r.random() < .5; two = r.random() < .6
    F = {(q, a, b): col(INF, r.integers(0, 3), False) for q in range(Q) for e in E for a, b in ([e, e[::-1]] if two else [e])}
    for q in range(Q):
        s = int(r.integers(V)); d = -r.integers(0, 8, V).astype(float); d[s] = 0; d[s] = -d.sum(); eq = r.random() < .6
        for v in range(V):
            w = {j: (1. if b == v else -1.) for (k, a, b), j in F.items() if k == q and v in (a, b)}
            if w: add(w, -d[v], -d[v] if eq else INF)
    for a, b in E:
        X = [col(1 if one else r.integers(1, 4), r.integers(3, 30), True) for _ in range(L)]; u = np.cumsum(r.integers(2, 12, L)); add({**{j: 1. for (q, x, y), j in F.items() if {x, y} == {a, b}}, **{j: -float(k) for j, k in zip(X, u)}}, -INF, float(r.choice([0, 0, 2])))
        if one and L > 1: add({j: 1. for j in X}, -INF, 1.)
    return [0.] * len(up), up, c, it, rows, rl, ru


def gen_g(seed):
    """手 c の網 (半分は、等式のつり合いの行の ±1 倍を容量の行に足して形を崩す) か、手 k の形"""
    r = np.random.default_rng(seed + 7)
    if r.random() < .3: return gen_k(seed)
    c, up, k, it, rows, rl, ru = gen_c(seed); eq = [i for i in range(len(rows)) if rl[i] == ru[i]]; cap = [i for i in range(len(rows)) if any(it[j] for j, _ in rows[i]) and any(not it[j] for j, _ in rows[i])]
    for _ in range(int(r.integers(0, 4)) if eq and cap else 0):
        i, e, s = int(r.choice(cap)), int(r.choice(eq)), float(r.choice([1., -1.])); d = dict(rows[i])
        for j, v in rows[e]: d[j] = d.get(j, 0.) + s * v
        rows[i] = sorted((j, v) for j, v in d.items() if v); rl[i] += s * rl[e]; ru[i] += s * rl[e]
    return c, up, k, it, rows, rl, ru


def gen_d(seed):
    """重なった切り替え: 0-1 の文字 2〜4 本の組 1〜3 組、流れ 3〜8 本。組の文字ごとに同じ行を写す (列の反転・行の向きは乱数)。目的の符号はそろう組とそろわない組"""
    r = np.random.default_rng(seed); G = [int(r.integers(2, 5)) for _ in range(int(r.integers(1, 4)))]; Z, F = sum(G), int(r.integers(3, 9)); n = Z + F
    neg = r.random(Z) < .3; c = [0.] * Z + [float(-r.integers(1, 9)) for _ in range(F)]; up = [1.] * Z + [float(r.integers(2, 12)) for _ in range(F)]; it = [True] * Z + [bool(r.random() < .3) for _ in range(F)]; rows, rl, ru = [], [], []
    def add(d, u):
        t = float(r.choice([1., -1.])); rows.append(sorted((j, t * v) for j, v in d.items() if v)); rl.append(-INF if t > 0 else -u); ru.append(u if t > 0 else INF)
    z = 0
    for k in G:
        s = r.choice([1., -1.]); mix = r.random() < .3
        for j in range(z, z + k): c[j] = float(r.integers(0, 15)) * (r.choice([1., -1.]) if mix else s) * (-1 if neg[j] else 1)
        for _ in range(int(r.integers(1, 4))):
            f = {Z + int(q): 1. for q in r.choice(F, int(r.integers(1, F + 1)), replace=False)}; M = float(r.integers(3, 25)); v, u = ((-M, 0.) if r.random() < .5 else (M, M + float(r.integers(0, 6))))
            for j in range(z, z + k): add({**f, j: -v if neg[j] else v}, u - v if neg[j] else u)
        z += k
    for _ in range(int(r.integers(1, 4))): add({Z + int(q): float(r.integers(1, 5)) for q in r.choice(F, int(r.integers(2, F + 1)), replace=False)}, float(r.integers(8, 50)))
    return [0.] * n, up, c, it, rows, rl, ru


GEN = {"r": gen_r, "f": gen_f, "d": gen_d, "c": gen_c, "g": gen_g, "t": gen_t, "l": gen_l, "k": gen_k, "K": gen_k, "p": gen_p, "n": gen_n, "m": gen_m, "h": gen_h}


def highs(p):
    import highspy
    lo, up, c, it, rows, rl, ru = p; h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("mip_rel_gap", 0.)
    for j in range(len(c)):
        h.addVar(lo[j], up[j]); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for d, l, u in zip(rows, rl, ru): h.addRow(l, u, len(d), np.array([j for j, _ in d], np.int32), np.array([v for _, v in d]))
    h.run(); s = h.modelStatusToString(h.getModelStatus()).lower(); return s, h.getInfo().objective_function_value if s == "optimal" else None


if __name__ == "__main__":
    if sys.argv[1] == "child":
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../scripts"))
        from mip_fuzz_bigm import ours, viol
        for s in range(int(sys.argv[3]), int(sys.argv[3]) + int(sys.argv[2])):
            p = GEN[sys.argv[4][0]](s)
            if not p[0]: continue   # 列のない問題
            st, z, x = ours(p); w = viol(p, x) if x else None; print("R " + json.dumps([s, st, z, w[0] if w else None]), flush=True)
        sys.exit()
    N, S0, arms = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3].split(",") if len(sys.argv) > 3 else ["k"]
    base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_") or k.startswith("ENOMOTO_T_FORMUP")} | dict(ENOMOTO_MIP_THREADS=os.environ.get("T", "1"), OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1") | ({} if os.environ.get("DEEP") == "0" else dict(ENOMOTO_MIP_PRELCG="0", ENOMOTO_MIP_ROOTLCG="0"))
    for a in arms:
        P = [(o, subprocess.Popen([sys.executable, __file__, "child", str(N), str(S0), a], env=base | ({"ENOMOTO_MIP_FORMUP": a} if o else {}), stdout=subprocess.PIPE, stderr=open(f"/tmp/fz_{os.getpid()}_{a}_{o}", "w"), text=True)) for o in (0, 1)]
        R = {o: {r[0]: r[1:] for r in (json.loads(l[2:]) for l in q.communicate()[0].splitlines() if l.startswith("R "))} for o, q in P}
        w0, err = [open(f"/tmp/fz_{os.getpid()}_{a}_{o}").read() for o in (0, 1)]; hit = sum("FORMUP" in l and " 0 rows" not in l and ("front" not in l or "no violated" in l) and " 0 fixed" not in l for l in err.splitlines())
        [os.unlink(f"/tmp/fz_{os.getpid()}_{a}_{o}") for o in (0, 1)]; bad = [0, 0]; inf = 0
        for s in range(S0, S0 + N):
            if not GEN[a[0]](s)[0]: continue
            t, z = highs(GEN[a[0]](s)); inf += t != "optimal"
            for o in (0, 1):
                r = R[o].get(s); ok = r is not None and (r[0] == "infeasible" if t == "infeasible" else r[0] == "optimal" and abs(r[1] - z) <= 1e-5 * (1 + abs(z)) and (r[2] or 0) <= 2e-6)
                if not ok:
                    bad[o] += 1
                    if bad[o] <= 5: print("食い違い", a, "入" if o else "切", s, r, "HiGHS", t, z)
        print(f"{a}: {N} 件 (解なし {inf})、手が当たった根 {hit}、食い違い 切 {bad[0]} 入 {bad[1]}、暫定解を切る警告 切 {w0.count('cuts off the incumbent')} 入 {err.count('cuts off the incumbent')} panic {err.count('panicked')}", flush=True)
