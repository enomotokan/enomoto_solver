"""E6: ベンダーズ分解の形の解探し。/home/user/venv_h/bin/python3 bdh.py <MPS> <prox|dual|why> <秒> [出発の .x]  → 1 行の JSON
- 元の問題の MPS を使う (出発の解の列の並びと合わせるため)。秒は HiGHS の求解の秒の合計 (親 + 部品)。壁の上限は 3 倍。
- prox: 親 (整数 + θ + 式) を「今の解との距離最小、値 ≤ 目標」で解く。目標 = 今の解と下界の間を二分 (親が実行不能なら目標まで下界が上がる)。出発なしは、親の最適な点から始める。
- dual: 整数を固めた LP の被約費用の大きい順に 1 本 (だめなら上下の組で 2 本) を動かして確かめる。
- why: 整数を固めた LP が不能な点で、理由の長さ (整数の数) と、理由を足して実行可能な点に着くまでの回数を、全体 whole・部品ごと comp・極小化 min で比べる。"""
import sys, json, time
from pathlib import Path
import numpy as np, scipy.sparse as sp, highspy
sys.path.insert(0, "/home/user/enomoto_solver/analysis/benders_20261228")
import bdlib as b, benders as B
OPT, INFEAS = B.OPT, B.INFEAS
f, how, T = sys.argv[1], sys.argv[2], float(sys.argv[3]); x0f = sys.argv[4] if len(sys.argv) > 4 else None
w0 = time.perf_counter(); P = b.read(f); ix = np.flatnonzero(P["int"]); nx = len(ix); tm = 0.0
h0 = b.quiet(); h0.readModel(f); lp0 = h0.getLp(); keep = np.array(lp0.col_upper_) - np.array(lp0.col_lower_) > 1e-12
M = B.Master(P, "std"); S = P["sense"]
clock = lambda: tm + M.t + M.t_low + sum(q.t for q in M.subs)
out = lambda **k: print(json.dumps(dict(problem=Path(f).name.split(".mps")[0], how=how, comps=M.K, ints=nx, secs=round(clock(), 2), wall=round(time.perf_counter() - w0, 1), **k), default=float))
left = lambda: T - clock() if time.perf_counter() - w0 < 3 * T else 0.0


def ev(x):
    """整数の点の本当の値と式。不能なら inf"""
    v, cs = P["c"][ix] @ x + M.off, []
    for k, q in enumerate(M.subs):
        c, z = q.sep(x, -1e30)
        if c is not None: cs.append((k, c))
        if z is None: return None, cs
        v += z
    return v, cs


def rowok(x): a = M.A0 @ x; return np.all(a >= M.r0[0] - 1e-6) and np.all(a <= M.r0[1] + 1e-6)


def mip(xb=None, target=None, tl=10.0, first=False):
    """親の MIP。xb があれば距離最小 (整数の列は |x - xb| を補助の列で測る)。戻り値: 状態, 整数の点, 下界"""
    global tm
    lp = M.h.getLp(); n, m = lp.num_col_, lp.num_row_; A = sp.csc_matrix((np.array(lp.a_matrix_.value_), np.array(lp.a_matrix_.index_), np.array(lp.a_matrix_.start_)), shape=(m, n)) if lp.a_matrix_.format_ == highspy.MatrixFormat.kColwise \
        else sp.csr_matrix((np.array(lp.a_matrix_.value_), np.array(lp.a_matrix_.index_), np.array(lp.a_matrix_.start_)), shape=(m, n)).tocsc()
    c, lo, up, rl, ru = (np.array(v, float) for v in (lp.col_cost_, lp.col_lower_, lp.col_upper_, lp.row_lower_, lp.row_upper_)); N = n
    if xb is not None:
        d = np.zeros(n); g = []
        for j in range(nx):
            if xb[j] <= lo[j]: d[j] = 1.0
            elif xb[j] >= up[j]: d[j] = -1.0
            else: g.append(j)
        A = sp.vstack([A, sp.csr_matrix(c[None, :])]).tocsr(); rl, ru = np.r_[rl, -b.INF], np.r_[ru, target - M.off]
        if g:
            G = sp.csr_matrix((np.ones(len(g)), (range(len(g)), g)), shape=(len(g), n)); I = sp.identity(len(g)); v = xb[g]
            A = sp.bmat([[A, None], [G, -I], [G, I]]).tocsr(); rl, ru = np.r_[rl, np.full(len(g), -b.INF), v], np.r_[ru, v, np.full(len(g), b.INF)]
            lo, up, d = np.r_[lo, np.zeros(len(g))], np.r_[up, np.full(len(g), b.INF)], np.r_[d, np.ones(len(g))]
        c = d; N = len(c)
    h = b.quiet(time_limit=max(0.5, min(tl, left()))); q = b.mklp(A, lo, up, c, rl, ru); q.integrality_ = [highspy.HighsVarType.kInteger if j < nx else highspy.HighsVarType.kContinuous for j in range(N)]
    if first: h.setOptionValue("mip_max_improving_sols", 1)
    h.passModel(q); tm += b.run(h); st, i = h.getModelStatus(), h.getInfo()
    if st == INFEAS or i.primal_solution_status != 2: return ("inf" if st == INFEAS else "none"), None, None
    return "ok", np.round(np.array(h.getSolution().col_value)[:nx]), i.mip_dual_bound


def start():
    if not x0f: return None, np.inf
    x = np.round(np.loadtxt(x0f)[keep][ix]); v, cs = ev(x); M.add(cs); return x, v


def prox():
    e_ = M.loop(1e30, True, left() / 2)[2]
    if not hasattr(M, "obj"): out(err="親の LP が解けない: " + e_); return
    lb = root = M.obj  # 元の LP は解かない (supportcase12 は単体法で 75 秒)。式が出なくなるか時間の半分まで
    x, z = start(); z0 = z; tr = [(round(clock(), 2), S * z)] if x is not None else []; n = fail = 0; s = 0.5; st = ""
    while left() > 0:
        n += 1
        if x is None: st, y, bd = mip()
        else: tg = z - s * (z - lb); st, y, _ = mip(x, tg)
        if st == "inf":
            if x is None: break
            lb = tg; s = 0.5
            if z - lb <= 1e-6 * max(1, abs(z)): break
            continue
        if st == "none":
            s /= 2; fail += 1
            if s < 1e-6: break
            continue
        v, cs = ev(y); k = M.add(cs)
        if v is not None and v < z - 1e-9 * max(1, abs(z)): x, z, s = y, v, 0.5; tr.append((round(clock(), 2), S * z))
        elif not k: s /= 2
    out(root=S * root, start=S * z0, best=S * z, bound=S * lb, iters=n, mipfail=fail, last=st, cuts=M.ncut, trace=tr)


def dual():
    x, z = start(); z0 = z
    if x is None: x = mip(first=True)[1]; z, cs = ev(x)
    tr = [(round(clock(), 2), S * z)]; n = 0; lo, up = M.lo0, M.up0; AT = M.A0.T.tocsr(); end = "local"
    while left() > 0:
        g = P["c"][ix].copy()  # θ_k ≥ r − g_k x なので、傾きは c − Σ g_k / p0
        for k, q in enumerate(M.subs):
            c, _ = q.sep(x, -1e30)
            if c is not None and c[0] > 0: g -= c[1] / c[0]
        dn, upm = np.where(x > lo, g, -np.inf), np.where(x < up, -g, -np.inf); mv = [(dn[j], j, -1) for j in np.flatnonzero(dn > 1e-9)] + [(upm[j], j, 1) for j in np.flatnonzero(upm > 1e-9)]; mv.sort(reverse=True); got = False
        both = sorted([(dn[j], j, -1) for j in range(nx) if np.isfinite(dn[j])] + [(upm[j], j, 1) for j in range(nx) if np.isfinite(upm[j])], reverse=True)
        cand = [[m] for m in mv] + [[a, c] for a in both[:60] for c in both[:300] if a[2] != c[2] and a[1] != c[1] and a[0] + c[0] > 1e-9]
        for m in cand:
            if left() <= 0: end = "time"; break
            y = x.copy()
            for _, j, d in m: y[j] += d
            if not rowok(y): continue
            n += 1; v, _ = ev(y)
            if v is not None and v < z - 1e-9 * max(1, abs(z)): x, z, got = y, v, True; tr.append((round(clock(), 2), S * z)); break
        if not got: break
    out(start=S * z0, best=S * z, tried=n, end=end if left() > 0 else "time", trace=tr)


def farkas(rows, cols, x, mini):
    """rows × cols の LP の不能の理由 (g·x ≥ r)。mini なら光線に入る行を 1 つずつ外して極小にする"""
    A = P["A"].tocsr(); c0 = P["c"].copy()
    def one(R):
        q = B.Sub(P, cols, R, "std"); c, v = q.sep(x, -1e30); M.t += q.t; return (c, q) if v == np.inf and c is not None else (None, q)
    c, q = one(rows)
    if c is None or not mini: return c
    R = rows; y = np.array(q.h.getDualRay()[-1])[: len(R)] if len(q.h.getDualRay()[-1]) else np.ones(len(R)); R1 = R[np.abs(y) > 1e-9]; c1, _ = one(R1)
    if c1 is not None: R, c = R1, c1
    i = 0
    while i < len(R) and left() > 0:
        R1 = np.delete(R, i); c1 = one(R1)[0] if len(R1) else None
        if c1 is not None: R, c = R1, c1
        else: i += 1
    return c


def why():
    global M, tm; cc, K, rc = b.split(P); C = np.flatnonzero(~P["int"]); comps = [(C[cc == k], np.flatnonzero(rc == k)) for k in range(K)]; comps = [q for q in comps if len(q[1])]; res = {}; T0 = T; allr = np.flatnonzero(rc >= 0)
    for mode in ("whole", "comp", "min"):
        M = B.Master(P, "std"); tm = 0.0; w = time.perf_counter(); L = []; it = 0; end = "time"
        while clock() < T and time.perf_counter() - w < 3 * T:
            it += 1; st, y, _ = mip(first=True)
            if st != "ok": end = st; break
            cs = []
            for cols, rows in ([(C, allr)] if mode == "whole" else comps):
                c = farkas(rows, cols, y, mode == "min")
                if c is not None: cs.append((0, (0.0, c[1], c[2]))); L.append(int(np.sum(np.abs(c[1]) > 1e-9)))
            if not cs: v = ev(y)[0]; end = "feasible" if v is not None and np.isfinite(v) else "unclear"; break
            if not M.add(cs): end = "no cut"; break
        res[mode] = dict(iters=it, end=end, reasons=len(L), len_med=float(np.median(L)) if L else None, len_max=max(L, default=None), secs=round(clock(), 2))
    out(res=res)


dict(prox=prox, dual=dual, why=why)[how]()
