"""中くらいの乱数の MIP を作る (数秒〜1 分、数千〜数万ノードを狙う)。誤答の検査 (run.py) 用。

python3 gen.py 置き場 型 種の始め 個数 [大きさの倍率]
型: bp (箱詰め、対称) / bp2 (bp59 と同じ型の箱詰め、FFD が下限より多いものだけ) / gapi (同じ機械の一般化割り当て、対称) / gapu (違う機械の一般化割り当て) /
    col (彩色、対称) / pcmax (同じ機械の並列機械 Cmax、対称) / rcmax (違う機械の並列機械 Cmax) /
    cfl (容量つき施設配置、単一の供給) / mkp (多次元ナップサック) / fcnf (固定費つきの流れ) / seq (大 M の順序づけ、1 機械・到着時刻・重みつき完了時刻)
みな最小化。種は random.Random(型の名前 + 種) で決まる。
"""
import random, sys
from pathlib import Path
import highspy
INF = highspy.kHighsInf


class M:
    def __init__(s, name): s.name, s.lb, s.ub, s.c, s.it, s.rows = name, [], [], [], [], []
    def var(s, lb=0, ub=1, c=0.0, integer=True):
        s.lb.append(lb); s.ub.append(ub); s.c.append(c); s.it.append(integer); return len(s.c) - 1
    def row(s, terms, lo=-INF, hi=INF): s.rows.append((terms, lo, hi))
    def write(s, path):
        lp = highspy.HighsLp(); n = len(s.c); lp.num_col_, lp.num_row_ = n, len(s.rows)
        lp.col_cost_, lp.col_lower_, lp.col_upper_ = s.c, s.lb, s.ub
        lp.row_lower_ = [r[1] for r in s.rows]; lp.row_upper_ = [r[2] for r in s.rows]
        cols = [[] for _ in range(n)]
        for i, (t, _, _) in enumerate(s.rows):
            for j, v in t:
                if v: cols[j].append((i, v))
        st, ix, vl = [0], [], []
        for cl in cols:
            for i, v in cl: ix.append(i); vl.append(float(v))
            st.append(len(ix))
        lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise
        lp.a_matrix_.start_, lp.a_matrix_.index_, lp.a_matrix_.value_ = st, ix, vl
        lp.a_matrix_.num_col_, lp.a_matrix_.num_row_ = n, len(s.rows)
        lp.integrality_ = [highspy.HighsVarType.kInteger if t else highspy.HighsVarType.kContinuous for t in s.it]
        h = highspy.Highs(); h.setOptionValue('output_flag', False); h.passModel(lp); h.writeModel(str(path))


def ffd(sz, cap):
    load = []
    for x in sorted(sz, reverse=True):
        k = next((k for k, l in enumerate(load) if l + x <= cap), None)
        if k is None: load.append(x)
        else: load[k] += x
    return len(load)


def bp(g, f):
    n = g.randint(25, 45); cap = g.choice([1000, 10000, 100000]); a, b = g.choice([(.2, .65), (.1, .5), (.05, .35), (.25, .5)])
    sz = [g.randint(int(a * cap), int(b * cap)) for _ in range(n)]; K = ffd(sz, cap)
    m = M('bp'); y = [m.var(c=1) for _ in range(K)]; x = [[m.var() for _ in range(K)] for _ in range(n)]
    for i in range(n): m.row([(x[i][k], 1) for k in range(K)], 1, 1)
    for k in range(K): m.row([(x[i][k], sz[i]) for i in range(n)] + [(y[k], -cap)], hi=0)
    return m


def bp2(g, f):
    """bp59 (packalns_20261225/gen2.py) と同じ型: 容量 1 万〜10 万で大きさがほとんど重ならず、FFD が下限より多いものだけ (当たるまで引き直す)。"""
    while True:
        n = g.randint(30, 45); cap = g.choice([10000, 30000, 100000]); a, b = g.choice([(.2, .65), (.1, .5), (.05, .35), (.25, .5)])
        sz = [g.randint(int(a * cap), int(b * cap)) for _ in range(n)]; K = ffd(sz, cap)
        if K > -(-sum(sz) // cap): break
    m = M('bp2'); y = [m.var(c=1) for _ in range(K)]; x = [[m.var() for _ in range(K)] for _ in range(n)]
    for i in range(n): m.row([(x[i][k], 1) for k in range(K)], 1, 1)
    for k in range(K): m.row([(x[i][k], sz[i]) for i in range(n)] + [(y[k], -cap)], hi=0)
    return m


def gap(g, f, same):
    n = g.randint(28, 48); K = g.randint(5, 10)
    w = [[g.randint(50, 400)] * K if same else [g.randint(5, 25) for _ in range(K)] for _ in range(n)]
    c = [[g.randint(10, 50)] * K for _ in range(n)] if same else [[g.randint(10, 50) for _ in range(K)] for _ in range(n)]
    tot = sum(r[0] for r in w); cap = [int(tot / (K - 2) * g.uniform(1.0, 1.04))] * K if same else [int(sum(r[k] for r in w) / K * g.uniform(.5, .62)) for k in range(K)]
    m = M('gap'); x = [[m.var(c=c[i][k]) for k in range(K)] for i in range(n)]
    if same:  # 同じ機械: 使う機械に固定費を置き、対称を残す
        fc = g.randint(80, 200); y = [m.var(c=fc) for k in range(K)]
    for i in range(n): m.row([(x[i][k], 1) for k in range(K)], 1, 1)
    for k in range(K): m.row([(x[i][k], w[i][k]) for i in range(n)] + ([(y[k], -cap[k])] if same else []), hi=0 if same else cap[k])
    return m


def col(g, f):
    n = g.randint(30, 48); p = g.uniform(.2, .5)
    E = [(u, v) for u in range(n) for v in range(u + 1, n) if g.random() < p]
    adj = [set() for _ in range(n)]
    for u, v in E: adj[u].add(v); adj[v].add(u)
    cl = {}
    for v in sorted(range(n), key=lambda v: -len(adj[v])): cl[v] = min(set(range(n)) - {cl[u] for u in adj[v] if u in cl})
    K = max(cl.values()) + 1
    m = M('col'); w = [m.var(c=1) for _ in range(K)]; x = [[m.var() for _ in range(K)] for _ in range(n)]
    for v in range(n): m.row([(x[v][k], 1) for k in range(K)], 1, 1)
    for u, v in E:
        for k in range(K): m.row([(x[u][k], 1), (x[v][k], 1), (w[k], -1)], hi=0)
    return m


def cmax(g, f, same):
    n = g.randint(20, 36); K = g.randint(3, 7)
    bs = [g.randint(10, 99) for _ in range(n)]
    p = [[bs[j]] * K for j in range(n)] if same else [[bs[j] + g.randint(0, 9) for _ in range(K)] for j in range(n)]
    m = M('cmax'); C = m.var(0, INF, 1, False); x = [[m.var() for _ in range(K)] for _ in range(n)]
    for j in range(n): m.row([(x[j][k], 1) for k in range(K)], 1, 1)
    for k in range(K): m.row([(x[j][k], p[j][k]) for j in range(n)] + [(C, -1)], hi=0)
    return m


def cfl(g, f):
    F = g.randint(18, 30); C = g.randint(60, 110)
    P = [(g.random(), g.random()) for _ in range(F + C)]
    d = [g.randint(5, 35) for _ in range(C)]; cap = [g.randint(60, 200) for _ in range(F)]
    while sum(cap) < 1.3 * sum(d): cap = [int(c * 1.2) + 1 for c in cap]
    fc = [g.randint(300, 900) for _ in range(F)]
    m = M('cfl'); y = [m.var(c=fc[i]) for i in range(F)]
    x = [[m.var(c=round(100 * ((P[i][0] - P[F + j][0]) ** 2 + (P[i][1] - P[F + j][1]) ** 2) ** .5 * d[j] / 10, 3)) for j in range(C)] for i in range(F)]
    for j in range(C): m.row([(x[i][j], 1) for i in range(F)], 1, 1)
    for i in range(F): m.row([(x[i][j], d[j]) for j in range(C)] + [(y[i], -cap[i])], hi=0)
    for i in range(F):
        for j in range(C):
            if g.random() < .3: m.row([(x[i][j], 1), (y[i], -1)], hi=0)
    return m


def mkp(g, f):
    n = g.randint(40, 90); K = g.randint(5, 15); t = g.uniform(.25, .75)
    a = [[g.randint(1, 1000) for _ in range(n)] for _ in range(K)]
    c = [int(sum(a[k][j] for k in range(K)) / K + g.randint(0, 500)) for j in range(n)]
    m = M('mkp'); x = [m.var(c=-c[j]) for j in range(n)]
    for k in range(K): m.row([(x[j], a[k][j]) for j in range(n)], hi=int(t * sum(a[k])))
    return m


def fcnf(g, f):
    V = g.randint(30, 45); p = g.uniform(.1, .2)
    A = [(u, v) for u in range(V) for v in range(V) if u != v and g.random() < p]
    for v in range(V - 1): A.append((v, v + 1))
    A = sorted(set(A)); b = [0] * V
    for _ in range(g.randint(6, 12)):
        s, t, q = g.randrange(V), g.randrange(V), g.randint(10, 40)
        if s != t: b[s] -= q; b[t] += q
    T = sum(x for x in b if x > 0) or 1
    m = M('fcnf'); fl = []; ys = []
    for u, v in A:
        u_ = g.randint(T // 6 + 1, T // 2 + 1); fv = m.var(0, u_, g.randint(1, 10), False); y = m.var(c=g.randint(20, 120))
        m.row([(fv, 1), (y, -u_)], hi=0); fl.append(fv); ys.append(y)
    for v in range(V): m.row([(fl[e], 1) for e, (a_, b_) in enumerate(A) if b_ == v] + [(fl[e], -1) for e, (a_, b_) in enumerate(A) if a_ == v], b[v], b[v])
    return m


def seq(g, f):
    n = g.randint(11, 15); p = [g.randint(1, 20) for _ in range(n)]; r = [g.randint(0, sum(p) // 2) for _ in range(n)]; w = [g.randint(1, 10) for _ in range(n)]
    BM = sum(p) + max(r)
    m = M('seq'); S = [m.var(r[j], BM, w[j], False) for j in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            z = m.var()  # z=1 なら i が先
            m.row([(S[i], 1), (S[j], -1), (z, BM)], hi=BM - p[i])
            m.row([(S[j], 1), (S[i], -1), (z, -BM)], hi=-p[j])
    m.c = [ci for ci in m.c]  # 目的は Σ w (S + p) の定数を除いた Σ w S
    return m


T = dict(bp=bp, bp2=bp2, gapi=lambda g, f: gap(g, f, True), gapu=lambda g, f: gap(g, f, False), col=col,
         pcmax=lambda g, f: cmax(g, f, True), rcmax=lambda g, f: cmax(g, f, False), cfl=cfl, mkp=mkp, fcnf=fcnf, seq=seq)
if __name__ == '__main__':
    D = Path(sys.argv[1]); D.mkdir(parents=True, exist_ok=True); t = sys.argv[2]; s0, k = int(sys.argv[3]), int(sys.argv[4])
    f = int(sys.argv[5]) if len(sys.argv) > 5 else 1
    for s in range(s0, s0 + k):
        T[t](random.Random(f'{t}{s}'), f).write(D / f'{t}_{s}.mps'); print(f'{t}_{s}')
