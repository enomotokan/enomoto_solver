"""中くらいの乱数の MIP を作る (数秒〜1 分、数千〜数万ノードを狙う)。誤答の検査 (run.py) 用。

python3 gen.py 置き場 型 種の始め 個数 [大きさの倍率]
型: bp (箱詰め、対称) / bp2 (bp59 と同じ型の箱詰め、FFD が下限より多いものだけ) / gapi (同じ機械の一般化割り当て、対称) / gapu (違う機械の一般化割り当て) /
    bpc (独立な bp2 を 2〜3 個、成分分解) / bpo (bp2 + 連続のはみ出し) / bpi (需要つき、一般整数) / bpp (容量 2〜3 種、部分的な対称) /
    mkpd (mkp の品を写した平行な列) / cfls (同じ施設を並べた施設配置、連続の割り当て) /
    mmo (mmx の目的の向き・係数を変えたもの、種 % 6 で: 0 そのまま / 1 小数の係数と定数項 / 2 負の係数 (S = -T) / 3 最大化 / 4 最大化・負の列・定数項 / 5 実行不能) /
    mmx (最小最大: 目的は連続列 T 1 本、速さの違う機械 + 同じ機械に置けない組) /
    col (彩色、対称) / pcmax (同じ機械の並列機械 Cmax、対称) / rcmax (違う機械の並列機械 Cmax) /
    cfl (容量つき施設配置、単一の供給) / mkp (多次元ナップサック) / fcnf (固定費つきの流れ) / seq (大 M の順序づけ、1 機械・到着時刻・重みつき完了時刻)
mmo の 3・4 のほかはみな最小化。種は random.Random(型の名前 + 種) で決まる。
"""
import random, sys
from pathlib import Path
import highspy
INF = highspy.kHighsInf


class M:
    def __init__(s, name): s.name, s.lb, s.ub, s.c, s.it, s.rows, s.bp = name, [], [], [], [], [], []; s.sense, s.off = 1, 0.0  # sense -1 は最大化、off は目的の定数項  # bp: 普通の箱詰めの成分 (大きさ, 容量) の並び (truth_bp.py 用)
    def var(s, lb=0, ub=1, c=0.0, integer=True):
        s.lb.append(lb); s.ub.append(ub); s.c.append(c); s.it.append(integer); return len(s.c) - 1
    def row(s, terms, lo=-INF, hi=INF): s.rows.append((terms, lo, hi))
    def write(s, path):
        lp = highspy.HighsLp(); n = len(s.c); lp.num_col_, lp.num_row_ = n, len(s.rows)
        lp.col_cost_, lp.col_lower_, lp.col_upper_ = s.c, s.lb, s.ub
        lp.offset_ = s.off
        if s.sense == -1: lp.sense_ = highspy.ObjSense.kMaximize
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
    m = M('bp'); m.bp.append((sz, cap)); y = [m.var(c=1) for _ in range(K)]; x = [[m.var() for _ in range(K)] for _ in range(n)]
    for i in range(n): m.row([(x[i][k], 1) for k in range(K)], 1, 1)
    for k in range(K): m.row([(x[i][k], sz[i]) for i in range(n)] + [(y[k], -cap)], hi=0)
    return m


def bp2(g, f):
    """bp59 (packalns_20261225/gen2.py) と同じ型: 容量 1 万〜10 万で大きさがほとんど重ならず、FFD が下限より多いものだけ (当たるまで引き直す)。"""
    while True:
        n = g.randint(30, 45); cap = g.choice([10000, 30000, 100000]); a, b = g.choice([(.2, .65), (.1, .5), (.05, .35), (.25, .5)])
        sz = [g.randint(int(a * cap), int(b * cap)) for _ in range(n)]; K = ffd(sz, cap)
        if K > -(-sum(sz) // cap): break
    m = M('bp2'); m.bp.append((sz, cap)); y = [m.var(c=1) for _ in range(K)]; x = [[m.var() for _ in range(K)] for _ in range(n)]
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


def _bp2sz(g, lo, hi):
    """bp2 と同じ引き方 (FFD が下限より多いものだけ)。品の大きさと容量と FFD の箱の数を返す。"""
    while True:
        n = g.randint(lo, hi); cap = g.choice([10000, 30000, 100000]); a, b = g.choice([(.2, .65), (.1, .5), (.05, .35), (.25, .5)])
        sz = [g.randint(int(a * cap), int(b * cap)) for _ in range(n)]; K = ffd(sz, cap)
        if K > -(-sum(sz) // cap): return sz, cap, K


def _bpblock(m, sz, cap, K, over=None):
    if not over: m.bp.append((sz, cap))
    y = [m.var(c=1) for _ in range(K)]; x = [[m.var() for _ in range(K)] for _ in range(len(sz))]
    o = [m.var(0, over[0], over[1], False) for _ in range(K)] if over else None
    for i in range(len(sz)): m.row([(x[i][k], 1) for k in range(K)], 1, 1)
    for k in range(K): m.row([(x[i][k], sz[i]) for i in range(len(sz))] + [(y[k], -cap)] + ([(o[k], -1)] if o else []), hi=0)


def bpc(g, f):
    """成分分解 × 再スタート × オービトープ: 互いに独立な bp2 型の箱詰めを 2〜3 個並べる。"""
    m = M('bpc')
    for _ in range(g.randint(2, 3)): _bpblock(m, *_bp2sz(g, 26, 36))
    return m


def bpo(g, f):
    """対称性 × 連続列: bp2 型に、箱ごとの連続のはみ出し o (上限は容量の 5〜15%、単価は 1 箱の 1.5〜3 倍/容量) を足す。"""
    sz, cap, K = _bp2sz(g, 16, 24); m = M('bpo')
    _bpblock(m, sz, cap, K, (int(cap * g.uniform(.05, .15)), round(g.uniform(1.5, 3) / cap, 9)))
    return m


def bpi(g, f):
    """対称性 × 一般整数: 品の種類ごとの需要 d (1〜4) を、箱ごとの一般整数 x (0..d) で詰める (切り出しの割り当て型)。"""
    while True:
        T = g.randint(10, 18); cap = g.choice([10000, 30000, 100000]); a, b = g.choice([(.1, .5), (.05, .35), (.2, .45)])
        s = [g.randint(int(a * cap), int(b * cap)) for _ in range(T)]; d = [g.randint(1, 4) for _ in range(T)]
        sz = [s[t] for t in range(T) for _ in range(d[t])]; K = ffd(sz, cap)
        if K > -(-sum(sz) // cap) and 25 <= len(sz) <= 50: break
    m = M('bpi'); m.bp.append((sz, cap)); y = [m.var(c=1) for _ in range(K)]; x = [[m.var(0, d[t]) for _ in range(K)] for t in range(T)]
    for t in range(T): m.row([(x[t][k], 1) for k in range(K)], d[t], d[t])
    for k in range(K): m.row([(x[t][k], s[t]) for t in range(T)] + [(y[k], -cap)], hi=0)
    return m


def bpp(g, f):
    """部分的な対称性: 箱の容量が 2〜3 種 (費用は容量にほぼ比例)。同じ種の箱どうしだけが入れ替えられる。"""
    sz, cap, K = _bp2sz(g, 22, 32); m = M('bpp')
    cls = [(cap, 1.0)] + [(int(cap * r), round(r * g.uniform(.95, 1.1), 4)) for r in g.sample([.6, .75, 1.3, 1.5], g.randint(1, 2))]
    cls = [(c, w) for c, w in cls if c >= max(sz)] or [(cap, 1.0)]
    y, x = [], [[] for _ in sz]
    for c, w in cls:
        for k in range(K if c == cap else max(2, int(K * cap / c * .6))):
            yk = m.var(c=w); y.append((yk, c))
            for i in range(len(sz)): x[i].append(m.var())
    for i in range(len(sz)): m.row([(v, 1) for v in x[i]], 1, 1)
    for k, (yk, c) in enumerate(y): m.row([(x[i][k], sz[i]) for i in range(len(sz))] + [(yk, -c)], hi=0)
    return m


def mkpd(g, f):
    """平行な列 (併合) × 再スタート: mkp の品を 2〜4 個ずつ同じ係数で写す。"""
    n = g.randint(15, 30); K = g.randint(5, 12); t = g.uniform(.25, .6); r = [g.randint(2, 4) for _ in range(n)]
    a = [[g.randint(1, 1000) for _ in range(n)] for _ in range(K)]
    c = [int(sum(a[k][j] for k in range(K)) / K + g.randint(0, 500)) for j in range(n)]
    m = M('mkpd'); x = [[m.var(c=-c[j]) for _ in range(r[j])] for j in range(n)]
    for k in range(K): m.row([(v, a[k][j]) for j in range(n) for v in x[j]], hi=int(t * sum(a[k][j] * r[j] for j in range(n))))
    return m


def cfls(g, f):
    """対称性 × 連続列 × 再スタート: 同じ場所・同じ費用の施設を 2〜4 個ずつ置き、客の割り当ては連続 (分けてよい)。"""
    L = g.randint(8, 14); C = g.randint(70, 120)
    P = [(g.random(), g.random()) for _ in range(L + C)]; d = [g.randint(5, 35) for _ in range(C)]
    loc = [(l, cp, fc) for l in range(L) for cp, fc, k in [(g.randint(80, 220), g.randint(300, 900), g.randint(2, 4))] for _ in range(k)]  # 同じ場所の施設は容量・費用も同じ
    while sum(c for _, c, _ in loc) < 1.3 * sum(d): loc = [(l, int(c * 1.2) + 1, fc) for l, c, fc in loc]
    m = M('cfls'); y = [m.var(c=fc) for _, _, fc in loc]
    x = [[m.var(0, 1, round(100 * ((P[l][0] - P[L + j][0]) ** 2 + (P[l][1] - P[L + j][1]) ** 2) ** .5 * d[j] / 10, 3), False) for j in range(C)] for l, _, _ in loc]
    for j in range(C): m.row([(x[i][j], 1) for i in range(len(loc))], 1, 1)
    for i, (_, cp, _) in enumerate(loc): m.row([(x[i][j], d[j]) for j in range(C)] + [(y[i], -cp)], hi=0)
    for i in range(len(loc)):
        for j in range(C):
            if d[j] * 4 > loc[i][1]: m.row([(x[i][j], 1), (y[i], -1)], hi=0)
    return m


def mmx(g, f):
    """目的が連続列 1 本の最小最大: 仕事を K 台に割り当て、各機械の負荷 / 速さ の最大 T を小さく。速さは 2〜3 種 (部分的な対称)、同じ機械に置けない組つき。"""
    n = g.randint(14, 26); K = g.randint(3, 5)
    sp = g.sample([1, 1.5, 2, 3], g.randint(2, 3)); s = sorted(g.choice(sp) for _ in range(K))
    p = [g.randint(10, 99) for _ in range(n)]
    E = {tuple(sorted(g.sample(range(n), 2))) for _ in range(n // 2)}
    m = M('mmx'); T = m.var(0, INF, 1, False); x = [[m.var() for _ in range(K)] for _ in range(n)]
    for j in range(n): m.row([(x[j][k], 1) for k in range(K)], 1, 1)
    for k in range(K): m.row([(x[j][k], p[j]) for j in range(n)] + [(T, -s[k])], hi=0)
    for a, b in E:
        for k in range(K): m.row([(x[a][k], 1), (x[b][k], 1)], hi=1)
    return m


def mmo(g, f, v=None):
    """mmx の目的を変えたもの (ENOMOTO_MIP_OBJUB の検査用)。v は種 % 6 (__main__ で渡す)。"""
    n = g.randint(14, 26); K = g.randint(3, 5)
    sp = g.sample([1, 1.5, 2, 3], g.randint(2, 3)); s = sorted(g.choice(sp) for _ in range(K))
    p = [g.randint(10, 99) for _ in range(n)]
    E = {tuple(sorted(g.sample(range(n), 2))) for _ in range(n // 2)}
    if v == 5: E |= {(a, b) for a in range(K + 1) for b in range(a + 1, K + 1)}  # K + 1 個の互いに置けない仕事: 実行不能
    m = M('mmo'); neg = v in (2, 4)
    T = m.var(-INF, 0, 0.0, False) if neg else m.var(0, INF, 0.0, False)  # neg なら S = -T
    m.c[T] = {0: 1.0, 1: 0.37, 2: -1.0, 3: -1.0, 4: 2.5, 5: 1.0}[v]
    m.off = {1: 12.5, 3: -3.25, 4: 7.0}.get(v, 0.0); m.sense = -1 if v in (3, 4) else 1
    x = [[m.var() for _ in range(K)] for _ in range(n)]
    for j in range(n): m.row([(x[j][k], 1) for k in range(K)], 1, 1)
    for k in range(K): m.row([(x[j][k], p[j]) for j in range(n)] + [(T, s[k] if neg else -s[k])], hi=0)
    for a, b in E:
        for k in range(K): m.row([(x[a][k], 1), (x[b][k], 1)], hi=1)
    return m


def dwb(g, f, v=None):
    """ENOMOTO_MIP_DWBOUND の検査用 (HEAD5 の依頼): K 個の塊 (塊ごとに一般整数 x と 2 値 y、整数の行 3〜8 本) を、y だけに掛かる少数の結ぶ行でつなぐ。
    塊の行は x を含む (全整数・混合の型)、結ぶ行は 2 値だけ (個数・ナップサック・集合分割の型) なので、型の組で塊に分かれる。
    同じ型の塊は右辺・係数・上下限が同じ (仲間)。v は種 % 6 (__main__ で渡す):
    0 = 型 2〜3 種、塊ごとに費用が違う / 1 = 全部同じ塊・同じ費用 (対称、noswot 型) / 2 = 全部の塊を動かす要求 + 塊の中のきつい下限 (実行不能が混じる、wolgan 型)
    3 = 上限のない整数列と連続列 (資源の買い足し) 入り / 4 = 結ぶ行が等式 / 5 = 型 0 の塊は費用が全部 0 (ほかの塊は普通)"""
    K = g.randint(5, 10); NT = 1 if v == 1 else g.randint(2, 3); Q = g.randint(2, 3)
    ty = []
    for _ in range(NT):
        n = g.randint(6, 10); R = g.randint(3, 8); U = [g.randint(2, 5) for _ in range(n)]
        A = [[g.choice([0, 1, 2, 3, 5, 7, 9]) for _ in range(n)] for _ in range(R)]
        for i in range(R):
            while sum(1 for a in A[i] if a) < 3: A[i][g.randrange(n)] = g.randint(1, 9)
        cap = [max(max(A[i]), int(sum(a * u for a, u in zip(A[i], U)) * g.uniform(0.3, 0.55))) for i in range(R)]
        B = [[g.choice([0, 2, 3, 4]) for _ in range(Q)] for _ in range(R)]  # y が資源を足す量
        p = [g.randint(5, 30) for _ in range(n)]
        e = dict(inf=g.randrange(n) if v == 3 else -1, r2=g.uniform(0.25, 0.45), r5=g.uniform(0.5, 0.9))  # 型ごとに決める (塊ごとに変えると仲間でなくなる)
        ty.append((n, R, U, A, cap, B, p, e))
    m = M('dwb'); Y = []
    for k in range(K):
        n, R, U, A, cap, B, p, e = ty[k % NT]
        d = 0 if v == 1 else k  # v=1 以外は費用を塊ごとにずらす
        inf_j = e['inf']
        z0 = v == 5 and k % NT == 0  # v=5: 型 0 の塊は費用が全部 0
        x = [m.var(0, INF if j == inf_j else U[j], 0.0 if z0 else -(p[j] + (d * 7 + j) % 5), True) for j in range(n)]
        y = [m.var(0, 1, 0.0 if z0 else 4 + q + (d % 3), True) for q in range(Q)]
        s = m.var(0, INF, 6.5, False) if v == 3 else None
        for i in range(R):
            t = [(x[j], A[i][j]) for j in range(n) if A[i][j]] + [(y[q], -B[i][q]) for q in range(Q) if B[i][q]]
            if s is not None and i == 0: t.append((s, -1.0))
            if inf_j >= 0 and i == 0 and not A[i][inf_j]: t.append((x[inf_j], 1))
            m.row(t, hi=cap[i])
        m.row([(x[j], 1) for j in range(n)] + [(y[0], -sum(U) // 2)], hi=sum(U) // 3)  # y0 が無いと x はあまり使えない
        if v == 2: m.row([(x[j], A[0][j] + 1) for j in range(n)] + [(y[0], -int(sum((A[0][j] + 1) * U[j] for j in range(n)) * e['r2']))], lo=0)  # y0 を立てたら多く作る
        if v == 5: m.row([(x[j], p[j]) for j in range(n)] + [(y[1], -int(sum(p) * e['r5']))], lo=0)  # y1 を立てたら価値の下限
        Y.append(y)
    w = [g.randint(2, 9) for _ in range(K)]
    if v == 4:
        for q in range(Q): d = g.randint(1, K - 1); m.row([(Y[k][q], 1) for k in range(K)], d, d)
    elif v == 2:
        m.row([(Y[k][0], 1) for k in range(K)], lo=K)  # 全部の塊で y0 = 1
        m.row([(Y[k][1], w[k]) for k in range(K)], hi=sum(w) // 2)
    else:
        m.row([(Y[k][0], 1) for k in range(K)], hi=g.randint(max(1, K // 2), K - 1))
        m.row([(Y[k][1], w[k]) for k in range(K)], hi=sum(w) // 2)
        if v == 5: m.row([(Y[k][1], 1) for k in range(K)], lo=max(1, K // 3))  # 費用のある y1 を少しは立てる
    return m


def _bknap(a, b, U, cap):
    """有界ナップサック: max Σ a x、Σ b x <= cap、0 <= x <= U (整数) の最大値 (DP)。LP の最大値も返す (比の順に詰める)"""
    best = [0] + [-1] * cap
    for aj, bj, uj in zip(a, b, U):
        for _ in range(uj):
            for c in range(cap, bj - 1, -1):
                if best[c - bj] >= 0 and best[c - bj] + aj > best[c]: best[c] = best[c - bj] + aj
    ip = max(best); lp = 0.0; left = float(cap)
    for aj, bj, uj in sorted(zip(a, b, U), key=lambda t: -t[0] / t[1]):
        t = min(uj, left / bj); lp += aj * t; left -= bj * t
    return ip, lp


def dwc(g, f, v=None):
    """ENOMOTO_MIP_DWBOUND の「列生成が閉じる」道の検査用 (SUBCOMPACT の依頼)。v は種 % 4 (__main__ で渡す):
    0・1 = noswot 型: 同じ塊を K 個、Σ y_k <= L で結ぶ。塊は x <= U y と、奇数の容量のナップサック 2〜4 本。目的は −Σ p x (整数の刻み 1)。
          列生成の下界は L × (塊の整数の最良) で最適値に届き、LP の下界はナップサックの隙間の分だけ下。v=1 は塊ごとに費用を少しずらす
    2・3 = wolgan 型: 塊は x のナップサックで「作る量」を決め、2 値 y_kq (q < Q) を c Σ y <= Σ a x で立てる。結ぶ行 Σ y >= D は、
          整数の最大 K × floor(ip / c) より 1 大きく、LP の最大以下なので、LP は実行可能・整数では実行不能。v=2 は費用 0、v=3 は x に費用"""
    if v in (0, 1):
        K = g.randint(5, 9); L = g.randint(2, K - 2); n = g.randint(6, 9); R = g.randint(2, 4); U = [g.randint(1, 3) for _ in range(n)]
        A = [[g.choice([3, 4, 5, 6, 7, 9, 11]) for _ in range(n)] for _ in range(R)]
        cap = [int(sum(A[i][j] * U[j] for j in range(n)) * g.uniform(0.3, 0.5)) | 1 for i in range(R)]
        p = [g.randint(3, 15) for _ in range(n)]
        m = M('dwc'); Y = []
        for k in range(K):
            d = (k % 3) if v == 1 else 0
            x = [m.var(0, U[j], -(p[j] + (d if j == 0 else 0)), True) for j in range(n)]; y = m.var(0, 1, 0.0, True)
            for i in range(R): m.row([(x[j], A[i][j]) for j in range(n)] + [(y, -cap[i])], hi=0)
            m.row([(x[j], 1) for j in range(n)] + [(y, -sum(U))], hi=0)
            Y.append(y)
        m.row([(y, 1) for y in Y], hi=L)
        return m
    for _ in range(200):
        K = g.randint(4, 8); n = g.randint(5, 8); U = [g.randint(1, 3) for _ in range(n)]; Q = g.randint(3, 6)
        a = [g.randint(3, 12) for _ in range(n)]; b = [g.randint(3, 12) for _ in range(n)]
        cap = int(sum(bj * uj for bj, uj in zip(b, U)) * g.uniform(0.3, 0.5)); c = g.randint(5, 15)
        ip, lp = _bknap(a, b, U, cap); qi, ql = min(Q, ip // c), min(Q, lp / c)
        D = K * qi + 1
        if D <= K * ql - 0.5: break
    m = M('dwc'); Y = []
    for k in range(K):
        x = [m.var(0, U[j], g.randint(1, 9) if v == 3 else 0.0, True) for j in range(n)]; y = [m.var(0, 1, 0.0, True) for _ in range(Q)]
        m.row([(x[j], b[j]) for j in range(n)], hi=cap)
        m.row([(q, c) for q in y] + [(x[j], -a[j]) for j in range(n)], hi=0)
        m.row([(x[j], 1) for j in range(n)] + [(y[0], -1)], lo=0)  # x を少しは使う (塊の行を 3 本に)
        Y += y
    m.row([(q, 1) for q in Y], lo=D)
    return m


# ---- ENOMOTO_MIP_IMPLBTOL の検査用 (WIDECOEF の案、2026-12-26): 目的に連続列が 2 本以上あり、整数の係数の行 z >= Σ a x で下から押さえられる形
def ibf(g, f):
    """工場ごとの最小最大の和: min Σ w_k z_k。仕事を工場 k とその中の機械へ割り当て、z_k >= 各機械の負荷。w は 1〜5、工場 2〜4、機械は各 2〜3"""
    F = g.randint(2, 4); Mk = [g.randint(2, 3) for _ in range(F)]; n = g.randint(8, 14); p = [g.randint(5, 60) for _ in range(n)]
    m = M('ibf'); z = [m.var(0, INF, g.randint(1, 5), False) for _ in range(F)]
    x = [[[m.var() for _ in range(Mk[k])] for k in range(F)] for _ in range(n)]
    for j in range(n): m.row([(x[j][k][i], 1) for k in range(F) for i in range(Mk[k])], 1, 1)
    for k in range(F):
        for i in range(Mk[k]): m.row([(x[j][k][i], p[j]) for j in range(n)] + [(z[k], -1)], hi=0)
    for k in range(F): m.row([(x[j][k][i], 1) for j in range(n) for i in range(Mk[k])], lo=1)  # どの工場も 1 つは仕事を持つ
    return m


def ibd(g, f):
    """最大と最小の差: min zmax − zmin。各機械の負荷を zmin 以上 zmax 以下に (2 本の向きが逆)。機械 3〜5"""
    K = g.randint(3, 5); n = g.randint(8, 16); p = [g.randint(5, 60) for _ in range(n)]
    m = M('ibd'); zx = m.var(0, INF, 1, False); zn = m.var(0, INF, -1, False); x = [[m.var() for _ in range(K)] for _ in range(n)]
    for j in range(n): m.row([(x[j][k], 1) for k in range(K)], 1, 1)
    for k in range(K):
        m.row([(x[j][k], p[j]) for j in range(n)] + [(zx, -1)], hi=0); m.row([(x[j][k], p[j]) for j in range(n)] + [(zn, -1)], lo=0)
    return m


def ibt(g, f):
    """遅れの和: min Σ w_j T_j。1 台の機械、時刻の番号つきの 0/1 (x_jt = 仕事 j を t に始める)。T_j >= Σ_t (t + p_j − d_j) x_jt、T_j >= 0 (連続)"""
    n = g.randint(5, 8); p = [g.randint(1, 6) for _ in range(n)]; H = sum(p); d = [g.randint(p[j], max(p[j], int(H * 0.7))) for j in range(n)]
    m = M('ibt'); T = [m.var(0, INF, g.randint(1, 5), False) for _ in range(n)]
    x = [[m.var() for _ in range(H - p[j] + 1)] for j in range(n)]
    for j in range(n):
        m.row([(x[j][t], 1) for t in range(H - p[j] + 1)], 1, 1)
        m.row([(x[j][t], t + p[j] - d[j]) for t in range(H - p[j] + 1) if t + p[j] - d[j]] + [(T[j], -1)], hi=0)
    for t in range(H): m.row([(x[j][u], 1) for j in range(n) for u in range(max(0, t - p[j] + 1), min(t, H - p[j]) + 1)], hi=1)
    return m


def ibc(g, f):
    """最小最大 + 整数の費用: min 10 z + Σ c x (rcmax に割り当ての費用を足す)。機械 3〜5、処理時間は機械ごと"""
    K = g.randint(3, 5); n = g.randint(8, 16)
    m = M('ibc'); z = m.var(0, INF, 10, False); x = [[m.var(c=g.randint(0, 9)) for _ in range(K)] for _ in range(n)]
    pt = [[g.randint(5, 60) for _ in range(K)] for _ in range(n)]
    for j in range(n): m.row([(x[j][k], 1) for k in range(K)], 1, 1)
    for k in range(K): m.row([(x[j][k], pt[j][k]) for j in range(n)] + [(z, -1)], hi=0)
    return m


def ibe(g, f, v=None):
    """端数つき (正しさの本命): ちょうど等分できる重さを K 台に分ける min 10 z + Σ c x。z の下限 (v 偶数) か 1 本の行 (v 奇数) に base + δ の本物の端数。
    δ は 0.5・1/3・1e-3〜1e-6。目的の定数 −10 base で値を 0 近くに打ち消す (z を整数と取り違えると 10 ずれる)。c は 0/1"""
    K = g.randint(2, 4); mm = g.randint(3, 6); base = g.randint(50, 2000); dl = g.choice([0.5, 1 / 3, 1e-3, 1e-4, 1e-5, 1e-6]); w = []
    for _ in range(K):
        c = sorted(g.sample(range(base // (4 * mm), base - base // (4 * mm)), mm - 1)); w += [b - a for a, b in zip([0] + c, c + [base])]
    g.shuffle(w); n = len(w)
    m = M('ibe'); m.off = -10.0 * base; z = m.var(base + dl if v % 2 == 0 else 0, INF, 10, False)
    x = [[m.var(c=g.choice([0, 0, 1])) for _ in range(K)] for _ in range(n)]
    for j in range(n): m.row([(x[j][k], 1) for k in range(K)], 1, 1)
    for k in range(K): m.row([(x[j][k], w[j]) for j in range(n)] + [(z, -1)], hi=0)
    if v % 2: m.row([(z, 1)], lo=base + dl)
    return m


# ---- ENOMOTO_MIP_SYMCUT・SYMFIXW の検査用 (HEAD5 の依頼、2026-12-26): 群が巡回 (輪) なのでオービトープにならず、根で再スタートする形
def symr(g, f, v=None):
    """K 個の同じ塊を、塊 i と i+1 にまたがる行で輪につなぐ (memtree の cxgen.py を大きくしたもの)。v は種 % 3 (__main__ で渡す):
    0 = 集合被覆の塊 (費用 1〜3、隙間が小さく根で多く固定される) / 1 = 集合分割を混ぜた被覆 / 2 = ナップサックの塊 (2 値、輪の隣と同じ品を両方は取れない)"""
    K = g.randint(5, 9); m = M('symr')
    if v == 2:
        n = g.randint(8, 14); w = [g.randint(3, 20) for _ in range(n)]; p = [g.randint(5, 30) for _ in range(n)]; cap = int(sum(w) * g.uniform(0.35, 0.55))
        x = [[m.var(c=-p[j]) for j in range(n)] for _ in range(K)]; L = g.sample(range(n), n // 2)  # 輪の隣と取り合う品 (どの塊も同じ)
        for i in range(K):
            m.row([(x[i][j], w[j]) for j in range(n)], hi=cap)
            for j in L: m.row([(x[i][j], 1), (x[(i + 1) % K][j], 1)], hi=1)
        return m
    n = g.randint(10, 18); u = g.random() < 0.6; c = [g.randint(1, 3) if u else g.randint(5, 20) for _ in range(n)]
    x = [[m.var(c=c[j]) for j in range(n)] for _ in range(K)]
    rows = [set(g.sample(range(n), g.randint(2, 5))) for _ in range(g.randint(n // 2, n))]
    eq = [v == 1 and g.random() < 0.3 for _ in rows]
    link = [({j for j in g.sample(range(n), g.randint(1, 3))}, {j for j in g.sample(range(n), g.randint(1, 3))}) for _ in range(g.randint(2, 5))]
    for i in range(K):
        for S, e in zip(rows, eq): m.row([(x[i][j], 1) for j in S], 1, 1 if e else INF)
        for A, B in link: m.row([(x[i][j], 1) for j in A] + [(x[(i + 1) % K][j], 1) for j in B], lo=1)
    return m


T = dict(bp=bp, bp2=bp2, gapi=lambda g, f: gap(g, f, True), gapu=lambda g, f: gap(g, f, False), col=col,
         pcmax=lambda g, f: cmax(g, f, True), rcmax=lambda g, f: cmax(g, f, False), cfl=cfl, mkp=mkp, fcnf=fcnf, seq=seq,
         bpc=bpc, bpo=bpo, bpi=bpi, bpp=bpp, mkpd=mkpd, cfls=cfls, mmx=mmx, mmo=None, dwb=None, ibf=ibf, ibd=ibd, ibt=ibt, ibc=ibc, ibe=None, dwc=None, symr=None)
if __name__ == '__main__':
    D = Path(sys.argv[1]); D.mkdir(parents=True, exist_ok=True); t = sys.argv[2]; s0, k = int(sys.argv[3]), int(sys.argv[4])
    f = int(sys.argv[5]) if len(sys.argv) > 5 else 1
    for s in range(s0, s0 + k):
        (mmo(random.Random(f'{t}{s}'), f, s % 6) if t == 'mmo' else dwb(random.Random(f'{t}{s}'), f, s % 6) if t == 'dwb' else ibe(random.Random(f'{t}{s}'), f, s) if t == 'ibe' else dwc(random.Random(f'{t}{s}'), f, s % 4) if t == 'dwc' else symr(random.Random(f'{t}{s}'), f, s % 3) if t == 'symr' else T[t](random.Random(f'{t}{s}'), f)).write(D / f'{t}_{s}.mps'); print(f'{t}_{s}')
