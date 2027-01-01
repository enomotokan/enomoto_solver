"""A: 組の分枝の数え。python3 gub.py <問題> <書き出しの接頭辞 (…_t0)> <出力.jsonl> [count|tree|clq|dis|ecut|mix] [種=1]
書き出し (run_dump.py、ENOMOTO_MIP_DIAG_RECUTDUMP) の pool.mps (前処理の後の問題 + 根のカット + 大域の境界、最適値を打ち切り値に使った固定つき) を highspy の LP で解く。
ソルバーの木とは別の、外の小さな木で測る。1T、HiGHS の双対単体法。

count: 列の分枝 (強分枝の値が最良の列) で幅優先に浅い木 (31 節まで) を作り、各節で列の候補と組の候補を同じ数 (40 ずつ) まで両側とも LP で解く。
tree : 下界の小さい節から開く木 (最良優先) を 4 つの腕で作り、下界の伸びをノード数ごとに記す。C = 1 列、CR = 1 列 + もう LP にある行 (R)、MIX = 全種類。どれも軽い点数の上位 40 本を両側とも解き、同じ点数 (積) で競わせる。
組の候補:
  gub : 0-1 だけ・係数が同じで「ちょうど 1 つ / 高々 1 つ」の行。並べ方 4 つ (番号・目的・LP の値・同じ列を一番多く含むほかの行の係数) で前から足して和が半分に近い所で 2 つに割り、片側の和 = 0 で分ける。
  sum : 行の 0-1 の部分の和 (全部と、並べ方ごとの前の部分)。和が分数なら <= 切り下げ / >= 切り上げ。
  int : 行の一般整数の部分の和と、整数の列だけで係数がそろって整数の行の左辺。同じ分け方。
"""
import heapq, json, math, sys, time
import highspy, numpy as np
import clq as CQ
INF = highspy.kHighsInf
p, pre, out = sys.argv[1:4]; mode = sys.argv[4] if len(sys.argv) > 4 else "count"; seed = int(sys.argv[5]) if len(sys.argv) > 5 else 1
import os
NODES = int(os.environ.get("TN_NODES", 200)) if mode == "tree" else 31; WALL = float(sys.argv[6]) if len(sys.argv) > 6 else 600.0; ITLIM = 500; HV = int(os.environ.get("TN_HEAVY", 10**9))
T0 = time.time(); info = json.load(open(pre + "_info.json")); CUT = info["cutoff"]
def emit(**r):
    with open(out, "a") as f: f.write(json.dumps(dict(problem=p, mode=mode, seed=seed, **r)) + "\n")
h = highspy.Highs(); h.silent(); h.readModel(pre + "_pool.mps"); lp = h.getLp()
n = lp.num_col_; isint = np.array([t == highspy.HighsVarType.kInteger for t in lp.integrality_], bool) if len(lp.integrality_) else np.zeros(n, bool)
lp.integrality_ = []; lo0 = np.array(lp.col_lower_); up0 = np.array(lp.col_upper_); cost = np.array(lp.col_cost_)
for k, v in dict(solver="simplex", simplex_strategy=1, threads=1, presolve="off", random_seed=seed, parallel="off").items(): h.setOptionValue(k, v)
h.passModel(lp); h.setOptionValue("time_limit", WALL); h.run()
if h.getModelStatus() != highspy.HighsModelStatus.kOptimal: emit(err="root LP " + h.modelStatusToString(h.getModelStatus()), t=time.time() - T0); sys.exit()
z0 = h.getInfo().objective_function_value
# 根の LP で効いていないカットの行を外す (LP の値は同じ)
m0 = info["m"]
if mode != "count": # クリークは外す前の行 (カットも) から取る
    import scipy.sparse as sp
    _a = h.getLp().a_matrix_; _M = (sp.csc_matrix if _a.format_ == highspy.MatrixFormat.kColwise else sp.csr_matrix)((np.array(_a.value_), np.array(_a.index_), np.array(_a.start_)), shape=(h.getNumRow(), n)).tocsr()
    TAB = CQ.Table(*CQ.extract(_M, np.array(lp.row_lower_), np.array(lp.row_upper_), lo0, up0, isint & (lo0 >= 0) & (up0 <= 1), m0, n), n)
bs = h.getBasis(); drop = [i for i in range(m0, h.getNumRow()) if bs.row_status[i] == highspy.HighsBasisStatus.kBasic]
if drop: h.deleteRows(len(drop), np.array(drop, dtype=np.int32)); h.run(); z0 = h.getInfo().objective_function_value
if CUT is None: emit(err="打ち切り値なし"); sys.exit()
GAP = CUT - z0
if GAP <= 1e-9 * max(1, abs(CUT)): emit(err="根の LP が最適値に届いている", z0=z0, cut=CUT, t=time.time() - T0); sys.exit()
h.setOptionValue("objective_bound", CUT)
# 行の形
L = h.getLp(); A = L.a_matrix_; rlo = np.array(L.row_lower_); rup = np.array(L.row_upper_)
import scipy.sparse as sp
M = (sp.csc_matrix if A.format_ == highspy.MatrixFormat.kColwise else sp.csr_matrix)((np.array(A.value_), np.array(A.index_), np.array(A.start_)), shape=(L.num_row_, n)).tocsr()[:m0]; Mc = M.tocsc()
free = up0 - lo0 > 1e-9; isbin = isint & (lo0 == 0) & (up0 == 1); isgen = isint & free & ~isbin
gubs, sums, ints, seen = [], [], [], set()
for i in range(m0):
    J, a = M.indices[M.indptr[i]:M.indptr[i + 1]], M.data[M.indptr[i]:M.indptr[i + 1]]; k = free[J]; fx = float(a[~k] @ lo0[J[~k]]); J, a = J[k], a[k]
    if len(J) < 2: continue
    b = isbin[J]; o = np.argsort(J); J, a, b = J[o], a[o], b[o]; lo_, up_ = rlo[i] - fx, rup[i] - fx
    if b.all() and np.ptp(a) <= 1e-9 * abs(a[0]):
        c = a[0]; u = (up_ if c > 0 else lo_) / c if (up_ if c > 0 else lo_) not in (INF, -INF) else INF
        if abs(u - 1) < 1e-7:
            if ("g", key := J.tobytes()) not in seen: seen.add(("g", key)); gubs.append(J)
            continue
    if b.sum() >= 2 and ("s", key := J[b].tobytes()) not in seen: seen.add(("s", key)); sums.append(J[b])
    g = isgen[J]
    if g.sum() >= 2 and ("i", key := J[g].tobytes()) not in seen: seen.add(("i", key)); ints.append((J[g], np.ones(g.sum())))
    if isint[J].all() and not b.all() or isint[J].all() and np.ptp(a) > 1e-9:
        s = a / np.abs(a).min(); r = np.round(s)
        if np.abs(s - r).max() < 1e-9 and np.abs(r).max() <= 1e4:
            q = np.gcd.reduce(np.abs(r).astype(np.int64)); ints.append((J, r / q))
def mat(S): # 和の行列
    if not S: return None
    return sp.csr_matrix((np.concatenate([w for _, w in S]), np.concatenate([j for j, _ in S]), np.cumsum([0] + [len(j) for j, _ in S])), shape=(len(S), n))
G1 = [(j, np.ones(len(j))) for j in gubs]; S1 = [(j, np.ones(len(j))) for j in sums]; MG, MS, MI = mat(G1), mat(S1), mat(ints)
ROWINT = np.array([isint[M.indices[M.indptr[i]:M.indptr[i + 1]]].all() and np.abs(M.data[M.indptr[i]:M.indptr[i + 1]] - np.round(M.data[M.indptr[i]:M.indptr[i + 1]])).max(initial=0) < 1e-9 for i in range(m0)], bool) if mode in ('dis', 'tree', 'ecut', 'mix', 'rnd') else None
refc = {}
def refrow(k): # 組の列を一番多く含み、係数が 1 通りでないほかの行の係数 (順序の手がかり)
    if k not in refc:
        J = gubs[k]; cnt = np.bincount(np.concatenate([Mc.indices[Mc.indptr[j]:Mc.indptr[j + 1]] for j in J]), minlength=m0); best = None
        for i in np.argsort(-cnt, kind="stable")[:20]:
            if cnt[i] < 2: break
            v = np.asarray(M[i, J].todense()).ravel()
            if np.ptp(v) > 1e-9: best = v; break
        refc[k] = best
    return refc[k]
rng = np.random.default_rng(seed); tie = rng.random(n) * 1e-7
hist = {} # 候補ごとの、見た伸び (1 分数あたり、小さい側と大きい側の積の根) の平均
def fr(v): return v - math.floor(v)
def sugg_groups(x, lo, up, K):
    fx = np.minimum(x - np.floor(x), np.ceil(x) - x); isf = (fx > 1e-6) & isint; c = {"gub": [], "sum": [], "int": []}; f01 = isf.astype(float)
    def orders(J, k=None):
        yield "番号", np.arange(len(J))
        if np.ptp(cost[J]) > 0: yield "目的", np.argsort(cost[J], kind="stable")
        yield "LP", np.argsort(-x[J], kind="stable")
        if k is not None and (v := refrow(k)) is not None: yield "行", np.argsort(v, kind="stable")
    if MG is not None:
        nf = MG @ f01; K1 = np.argsort(-nf, kind="stable")[:200]
        for k in K1:
            if nf[k] < 2: break
            J = gubs[k]; J = J[up[J] > 0.5]; T = x[J].sum(); used = set()
            for nm, o in orders(J) if len(J) != len(gubs[k]) else orders(J, k):
                cs = np.cumsum(x[J[o]]); q = int(np.argmin(np.abs(cs[:-1] - T / 2))); A_ = np.sort(J[o[:q + 1]]); ky = A_.tobytes()
                if ky in used or cs[q] < 1e-6 or T - cs[q] < 1e-6: continue
                used.add(ky); c["gub"].append((min(cs[q], T - cs[q]) * math.sqrt(nf[k]), ("gub", nm, A_, np.setdiff1d(J, A_))))
            if (f := min(fr(T), 1 - fr(T))) > 1e-5: c["sum"].append((f * math.sqrt(nf[k]), ("sum", "組の全部", (J, np.ones(len(J))), T)))
    if MS is not None:
        nf = MS @ f01; v = MS @ x; K1 = np.argsort(-nf, kind="stable")[:200]
        for k in K1:
            if nf[k] < 2: break
            J = sums[k]; T = v[k]; used = set()
            if (f := min(fr(T), 1 - fr(T))) > 1e-5: c["sum"].append((f * math.sqrt(nf[k]), ("sum", "全部", (J, np.ones(len(J))), T)))
            for nm, o in orders(J):
                cs = np.cumsum(x[J[o]])[:-1]; d = np.minimum(cs - np.floor(cs), np.ceil(cs) - cs)
                if not len(d) or d.max() < 1e-5: continue
                mid = np.arange(1, len(cs) + 1) / len(o); q = int(np.argmax(np.where(d >= 0.3 * d.max(), 1 - np.abs(mid - 0.5), 0) + d * 1e-3)); A_ = np.sort(J[o[:q + 1]]); ky = A_.tobytes()
                if len(A_) < 2 or ky in used: continue
                used.add(ky); c["sum"].append((d[q] * math.sqrt(nf[k]), ("sum", "前の部分 " + nm, (A_, np.ones(len(A_))), float(cs[q]))))
    if MI is not None:
        nf = np.asarray((MI != 0).astype(float) @ f01).ravel(); v = MI @ x
        for k in np.argsort(-nf, kind="stable")[:400]:
            if nf[k] < 2: break
            T = v[k]
            if (f := min(fr(T), 1 - fr(T))) > 1e-5: c["int"].append((f * math.sqrt(nf[k]), ("int", "整数の和", ints[k], T)))
    def ky(d): return (d[0], d[2].tobytes()) if d[0] == "gub" else (d[0], d[2][0].tobytes(), d[2][1].tobytes())
    for t in c:
        L_, kk = [], set()
        for s, d in c[t]:
            if (q := ky(d)) not in kk: kk.add(q); w = hist.get(q); L_.append(((1, w[0] / w[1] * s) if w else (0, s), q, d))
        # 見た候補は見た伸びの順、見ていない候補は s の順。半分ずつ混ぜる
        a = sorted([e for e in L_ if e[0][0]], key=lambda e: -e[0][1]); b = sorted([e for e in L_ if not e[0][0]], key=lambda e: -e[0][1]); c[t] = [e for z in zip_long(a, b) for e in z if e]
    res = []; it = {t: iter(c[t]) for t in c}
    while len(res) < K and it:
        for t in list(it):
            e = next(it[t], None)
            if e is None: del it[t]
            elif len(res) < K: res.append((e[1], e[2], dict(zip(("s",), (e[0][1],)))))
    return [(q, d, s) for q, d, s in res]
def zip_long(a, b):
    for i in range(max(len(a), len(b))): yield (a[i] if i < len(a) else None, b[i] if i < len(b) else None)
def sugg_cols(x, lo, up, K):
    f = np.minimum(x - np.floor(x), np.ceil(x) - x); J = np.flatnonzero((f > 1e-6) & isint); a = []; b = []
    for j in J:
        w = hist.get(("c", int(j))); e = (w[0] / w[1] * f[j] if w else f[j] + tie[j] + 1e-3 * abs(cost[j]) / (np.abs(cost).max() + 1e-30), int(j)); (a if w else b).append(e)
    a.sort(reverse=True); b.sort(reverse=True); r = [e for z in zip_long(a, b) for e in z if e][:K]
    return [(("c", j), ("col", "", j, float(x[j])), {"s": s}) for s, j in r]
class Node: __slots__ = ("lb", "depth", "ch", "rows", "bas", "id", "pv", "par")
PAR = bool(os.environ.get("TN_PAR"))
CNORM = None; PA = {}
def unit(A_): l = np.sqrt(np.asarray(A_.multiply(A_).sum(axis=1)).ravel()); return sp.diags(1 / np.where(l > 1e-12, l, 1.0)) @ A_
def parallel(T_, nd, lo, up, y0): # TN_PAR: 候補の式・道の式・目的を並べ、|cos| を 8 通りで (生、列のノルムで割った形、射影 A・B・C、列のノルムで割った空間での射影 A・B・C)。A = 元の等式と固定の列、B = さらにこの節で固定された列と等式になった行、C = さらに双対が 0 でない行
    # 返すもの: 候補ごとに [種類, 罰金の両側, 実測の両側, 道の式との |cos| の最大 8 つ, 目的との |cos| 8 つ, 射影の長さ÷元の長さ (A・B・C)]、候補どうしの |cos| (100 倍の整数の上三角、8 通り)、射影の誤差の最大、C の行の数
    global CNORM
    from proj import Proj
    if CNORM is None: CNORM = np.sqrt(np.asarray(M.multiply(M).sum(axis=0)).ravel()); CNORM[CNORM < 1e-12] = 1.0
    V = [(np.asarray(piv(d)[0], np.int64), np.asarray(piv(d)[1], float)) for _, _, _, d, _ in T_] + [(np.asarray(a, np.int64), b) for a, b in nd.pv] + [(np.arange(n), np.where(free, cost, 0.0))]
    V = sp.csr_matrix((np.concatenate([w for _, w in V]), np.concatenate([j for j, _ in V]), np.cumsum([0] + [len(j) for j, _ in V])), shape=(len(V), n)); nc = len(T_); iu = np.triu_indices(nc, 1); G = []; L_ = []; err = 0.0
    for U in (unit(V), unit(V @ sp.diags(1 / CNORM))): G.append(np.abs((U @ U.T).toarray()))
    LL = h.getLp(); aa = LL.a_matrix_; N_ = (sp.csc_matrix if aa.format_ == highspy.MatrixFormat.kColwise else sp.csr_matrix)((np.array(aa.value_), np.array(aa.index_), np.array(aa.start_)), shape=(LL.num_row_, n)).tocsr(); eq = np.array(LL.row_upper_) - np.array(LL.row_lower_) < 1e-9; tight = eq | (np.abs(y0) > 1e-9); fr_ = up - lo > 1e-9
    for sc_ in (None, CNORM):
        if (sc_ is None) not in PA: PA[sc_ is None] = Proj(M[rup[:m0] - rlo[:m0] < 1e-9], free, sc_)
        for P_ in (PA[sc_ is None], Proj(N_[eq], fr_, sc_), Proj(N_[tight], fr_, sc_)): X, l, e = P_(V); G.append(np.abs(X @ X.T)); L_.append(l); err = max(err, e)
    pa = [g[:nc, nc:-1].max(axis=1) if nd.pv else np.zeros(nc) for g in G]
    return [[[kind(d), *(float(f"{v:.4g}") for v in s["pen"]), *(float(f"{v / GAP:.4g}") for v in g), [round(float(z[i]), 6) for z in pa], [round(float(z[i, -1]), 6) for z in G], [float(f"{z[i]:.3g}") for z in L_[:3]]] for i, (_, g, k, d, s) in enumerate(T_)], [np.minimum(100, np.round(100 * g[iu])).astype(int).tolist() for g in G], err, [int(eq.sum()), int(tight.sum()), int(fr_.sum())]]
def setb(J, lo, up): J = np.asarray(J, dtype=np.int32); h.changeColsBounds(len(J), J, np.asarray(lo, float), np.asarray(up, float))
stat = dict(lps=0, iters=0)
def solve(z, full=False):
    h.setOptionValue("simplex_iteration_limit", 2147483647 if full else ITLIM); h.setOptionValue("time_limit", h.getRunTime() + 120)
    h.run(); st = h.getModelStatus(); i = h.getInfo(); stat["lps"] += 1; stat["iters"] += max(0, i.simplex_iteration_count); S = highspy.HighsModelStatus
    if st == S.kUnknown: # 数値の乱れで止まった: 続きから、だめなら基底なしで解き直す (leo1 で約 1%)
        h.run(); st = h.getModelStatus()
        if st == S.kUnknown: h.clearSolver(); h.setOptionValue("simplex_iteration_limit", 2147483647); h.run(); st = h.getModelStatus()
        i = h.getInfo(); stat["iters"] += max(0, i.simplex_iteration_count); stat["unk"] = stat.get("unk", 0) + 1
    if st in (S.kInfeasible, S.kObjectiveBound): return CUT, "cut"
    if st == S.kOptimal: v = i.objective_function_value; return (CUT, "cut") if v >= CUT else (max(v, z), "opt")
    v = i.objective_function_value
    return (min(max(v, z), CUT) if i.dual_solution_status == 2 and math.isfinite(v) else z), "lim"
def sides(d, lo, up): # 両側: (列の変更, 行の変更)
    if d[0] == "col": j = d[2]; v = d[3]; return ((j, lo[j], math.floor(v)),), ((j, math.ceil(v), up[j]),)
    if d[0] == "gub": return tuple((int(j % n), float(j >= n), float(j >= n)) for j in d[2]), tuple((int(j % n), float(j >= n), float(j >= n)) for j in d[3])
def probe(z, d, bas, lo, up, cols, ok=True):
    r = []
    if d[0] == "one": return try0(d[2], z, bas, lo, up) - z, try1(d[2], d[3], z, bas, lo, up) - z
    if d[0] in ("col", "gub"):
        for s in sides(d, lo, up):
            J = [e[0] for e in s]; h.setBasis(bas)
            if any(lo[e[0]] > e[2] or up[e[0]] < e[1] for e in s): r.append(CUT); continue
            setb(J, [e[1] for e in s], [e[2] for e in s]); r.append(solve(z)[0]); setb(J, lo[J], up[J])
    else:
        J, w = d[2]; i = h.getNumRow(); h.addRow(-INF, INF, len(J), np.asarray(J, dtype=np.int32), np.asarray(w, float)); b2 = h.getBasis()
        b2.row_status = list(bas.row_status) + [highspy.HighsBasisStatus.kBasic]; b2.col_status = bas.col_status; b2.valid = True
        for a, b in ((-INF, math.floor(d[3])), (math.ceil(d[3]), INF)):
            h.setBasis(b2); h.changeRowBounds(i, a, b); r.append(solve(z)[0])
        h.deleteRows(1, np.array([i], dtype=np.int32))
    return r[0] - z, r[1] - z
EPS = 1e-6 * GAP
def sugg_clq(x, lo, up, dj, K): # tree の腕 K: 本命の形。出どころを混ぜて、クリークごとの割り方を並べる。見た候補は見た伸びの順
    L_, kk = [[], []], set()
    for c, T, sr in TAB.pick(x, lo, up, 10):
        for A_, B_, nm in CQ.splits(c, x, cost, dj, n):
            q = ("k", A_.tobytes(), B_.tobytes())
            if q in kk: continue
            kk.add(q); v = np.where(A_ < n, x[A_ % n], 1 - x[A_ % n]).sum(); s = max(min(v, 1 - v), 1e-6); w = hist.get(q); L_[0 if w else 1].append((w[0] / w[1] * s if w else s, q, ("one", sr + " " + nm[0], A_, B_)))
    return [(q, d, {"s": s}) for s, q, d in [e for z in zip_long(*[sorted(v, key=lambda e: -e[0]) for v in L_]) for e in z if e][:K]]
def disj(x, lo, up, lim=200): # D: 単体表の行から出る GMI の元の離接 (π x <= ⌊⌋ | >= ⌈⌉)。π は整数の列だけ (全部が整数の行の余りは、行の式に戻して入れる)。深さ = 非基底の空間で、切れる平面までの距離
    nc = h.getNumCol(); nr = h.getNumRow(); bv = np.asarray(h.getBasicVariables()[1]); S_ = h.getSolution(); rv = np.array(S_.row_value); B_ = h.getBasis(); nb = highspy.HighsBasisStatus; LL = h.getLp(); rl, ru = np.array(LL.row_lower_), np.array(LL.row_upper_)
    cs = B_.col_status; cN = np.array([s != nb.kBasic for s in cs]); rN = np.array([s != nb.kBasic for s in B_.row_status]); fx = np.minimum(x - np.floor(x), np.ceil(x) - x); ks = [k for k, b in enumerate(bv) if b >= 0 and isint[b] and fx[b] > 1e-3]; ks.sort(key=lambda k: -fx[bv[k]]); out = []; seen = set()
    cU = cN & (up - x < x - lo); rU = rN & (np.abs(ru - rv) < np.abs(rv - rl)); cF = up - lo < 1e-9; rF = ru - rl < 1e-9
    for k in ks[:lim]:
        b = bv[k]; f0 = x[b] - math.floor(x[b]); a = np.asarray(h.getReducedRow(k)[1]).copy(); y = -np.asarray(h.getBasisInverseRow(k)[1]) # x_b + Σ a_j x_j + Σ y_i r_i = 0 (i, j は非基底)
        a[~cN] = 0; y[~rN] = 0; a[np.abs(a) < 1e-9] = 0; y[np.abs(y) < 1e-9] = 0
        if abs(x[b] + a @ x + y @ rv) > 1e-5 * max(1, abs(x[b])): continue
        pi = np.zeros(nc); pi[b] = 1.0; gs = 0.0; rk = []
        for v, up_, fixed, INTG, tgt in ((a, cU, cF, isint, 0), (y, rU, rF, ROWINT, 1)):
            J = np.flatnonzero(v); s = np.where(up_[J], -v[J], v[J]) # ずらした変数 (>= 0) の係数
            I = INTG[J] if len(INTG) == len(v) else np.concatenate([INTG, np.zeros(len(v) - len(INTG), bool)])[J]; f = s - np.floor(s); dn = f <= f0 + 1e-12; r = np.where(dn, np.floor(s), np.ceil(s)) * I
            gm = np.where(I, np.where(dn, f / f0, (1 - f) / (1 - f0)), np.where(s > 0, s / f0, -s / (1 - f0))); gs += float((gm[~fixed[J]] ** 2).sum()); q = r * np.where(up_[J], -1.0, 1.0)
            if tgt == 0: pi[J] += q
            else: rk = [(i, w) for i, w in zip(J, q) if w]
        for i, w in rk: pi[M.indices[M.indptr[i]:M.indptr[i + 1]]] += w * M.data[M.indptr[i]:M.indptr[i + 1]]
        pi = np.round(pi, 9); J = np.flatnonzero(pi); w = pi[J]
        if len(J) < 2 or np.abs(w).max() > 1e4 or np.abs(w - np.round(w)).max() > 1e-7 or not isint[J].all(): continue # 1 列だけの離接は列の分枝そのもの
        w = np.round(w); v = float(w @ x[J]); ky = (J.tobytes(), w.tobytes())
        if min(fr(v), 1 - fr(v)) < 1e-4 or ky in seen: continue
        seen.add(ky); out.append((1 / math.sqrt(max(gs, 1e-30)), ("d",) + ky, ("sum", "D", (J.astype(np.int64), w), v)))
    out.sort(key=lambda e: -e[0]); return out
def phi(g): # 伸びの組 g で隙間を閉じるまでの木の大きさの伸び率: Σ exp(-t g_i) = 1 の t (木の大きさは exp(t) の目安。小さいほど良い)
    g = [max(v, 1e-9) for v in g]; a, b = 0.0, 1.0
    while sum(math.exp(-b * v) for v in g) > 1: b *= 2
    for _ in range(60): m = (a + b) / 2; a, b = (m, b) if sum(math.exp(-m * v) for v in g) > 1 else (a, m)
    return b
def zero(L_): return [(int(j % n), float(j >= n), float(j >= n)) for j in L_]
def ones(A_): return np.asarray(A_ % n, np.int32), np.where(A_ < n, 1.0, -1.0), 1 - float((A_ >= n).sum()) # 文字の和 >= 1 の行
def try0(L_, z, bas, lo, up): # 文字 L_ を全部 0
    J = L_ % n
    if ((L_ >= n) & (up[J] < 1) | (L_ < n) & (lo[J] > 0)).any(): return CUT
    h.setBasis(bas); v = (L_ >= n) * 1.0; setb(J, v, v); r = solve(z)[0]; setb(J, lo[J], up[J]); return r
def try1(A_, B_, z, bas, lo, up): # A から 1 つ、B は全部 0
    J, w, r0 = ones(A_); i = h.getNumRow(); h.addRow(r0, INF, len(J), J, w); b2 = h.getBasis(); b2.col_status = bas.col_status; b2.row_status = list(bas.row_status) + [highspy.HighsBasisStatus.kBasic]; b2.valid = True
    K_ = B_ % n; v = (B_ >= n) * 1.0; h.setBasis(b2)
    if len(K_): setb(K_, v, v)
    r = solve(z)[0]
    if len(K_): setb(K_, lo[K_], up[K_])
    h.deleteRows(1, np.array([i], dtype=np.int32)); return r
def clqnode(z, x, dj, bas, lo, up, bc): # clq: クリークを出どころごとに 5 つ、割り方全部。A0・A1 (本命)、B0・B1 (A と B を入れ替えた本命)、A0・B0 (対照、重なりあり)、A1・B1・なし (対照、3 つ)
    r = []; ids = {}
    for c, T, sr in TAB.pick(x, lo, up, 5):
        S = []
        for A_, B_, nm in CQ.splits(c, x, cost, dj, n):
            g = [try0(A_, z, bas, lo, up), try1(A_, B_, z, bas, lo, up)] + ([try0(B_, z, bas, lo, up), try1(B_, A_, z, bas, lo, up)] if len(B_) else [z, CUT]); pr = [CQ.propagate(M, Mc, rlo, rup, lo, up, isint, L_, n, None, None) for L_ in (A_, B_)]
            vA = float(np.where(A_ < n, x[A_ % n], 1 - x[A_ % n]).sum()); S.append(dict(src=sr, len=len(c), T=round(T, 6), nm=nm, vA=round(vA, 6), g=[(v - z) / GAP for v in g], pr=pr, id=ids.setdefault(c.tobytes(), len(ids))))
        if S:
            g0 = (try0(c, z, bas, lo, up) - z) / GAP
            for e in S: a0, a1, b0, b1 = e["g"]; e["g0"] = g0; e["phi"] = [phi((a0, a1)), phi((b0, b1)), phi((a0, b0)), phi((a1, b1, g0))]
        r += S
    return r, phi([v / GAP for v in bc[1]])
def side_dual(J, w, a, b): # 行 a <= w x <= b を足して解き、行の双対だけの式 (π_k x >= b_k) を返す。実行不能・打ち切りなら None
    i = h.getNumRow(); h.addRow(a, b, len(J), np.asarray(J, np.int32), np.asarray(w, float)); h.setOptionValue("objective_bound", INF); v = solve(-INF, True); h.setOptionValue("objective_bound", CUT); r = None
    if v[1] == "cut" and h.getModelStatus() != highspy.HighsModelStatus.kInfeasible or v[1] == "opt":
        S_ = h.getSolution(); y = np.array(S_.row_dual); LL = h.getLp(); l, u = np.array(LL.row_lower_), np.array(LL.row_upper_); y[((y > 0) & (l <= -INF)) | ((y < 0) & (u >= INF))] = 0; y[np.abs(y) < 1e-11] = 0; aa = LL.a_matrix_
        N_ = (sp.csc_matrix if aa.format_ == highspy.MatrixFormat.kColwise else sp.csr_matrix)((np.array(aa.value_), np.array(aa.index_), np.array(aa.start_)), shape=(LL.num_row_, n)); nz = y != 0
        r = (np.asarray(N_.T @ y).ravel(), float(y[nz] @ np.where(y > 0, l, u)[nz]), np.array(S_.col_dual), np.array(S_.row_dual), b if b < INF else a, N_, l, u)
    h.deleteRows(1, np.array([i], dtype=np.int32)); return r
def dcut(s0, s1, x, lo, up, norm, P=None): # 離接カット α x >= β。境界 lo・up で正しい。norm 1 = 両側の双対の式をそのまま合わせる。
    # norm 2 = 親の LP の式を引いてから、右辺をそろえて合わせる (交差カットの形): (d0 - dk) x + (y0 - yk) A x = u_k π x >= u_k π0_k を、境界・行の余り (>= 0) で書き直し、右辺で割って係数ごとに大きい方
    fl, fu = lo > -INF, up < INF; atl = np.where(fl, x - lo, INF) <= np.where(fu, up - x, INF); s = np.where(atl, lo, up); bad = np.abs(s) >= INF; s = np.where(bad, 0, s); sg = np.where(atl, 1.0, -1.0)
    if norm == 1:
        a0, b0, a1, b1 = s0[0], s0[1], s1[0], s1[1]
        if ((np.abs(a0 - a1) > 1e-9) & bad).any(): return None
        al = np.where(atl, np.maximum(a0, a1), np.minimum(a0, a1)); be = min(b0 - float(a0 @ s), b1 - float(a1 @ s)) + float(al @ s)
    else:
        d0, y0 = P; A_ = s0[5][:-1]; l, u = s0[6][:-1], s0[7][:-1]; r = A_ @ x; rl = np.where(l > -INF, r - l, INF) <= np.where(u < INF, u - r, INF); rb = np.where(rl, l, u); rn = np.abs(rb) >= INF; rb = np.where(rn, 0, rb); rs = np.where(rl, 1.0, -1.0); C_ = []
        for sk in (s0, s1):
            dc, dy = d0 - sk[2], y0 - sk[3][:-1]; rhs = sk[3][-1] * sk[4] - float(dc @ s) - float(dy @ rb)
            if rhs <= 1e-7 * GAP or ((np.abs(dy) > 1e-9) & rn).any() or ((np.abs(dc) > 1e-9) & bad).any(): return None
            C_.append((dc * sg / rhs, dy * rs / rhs))
        cx, cs = np.maximum(C_[0][0], C_[1][0]), np.maximum(C_[0][1], C_[1][1]); cs[rn] = 0; cx[bad] = 0; al = cx * sg + A_.T @ (cs * rs); be = 1 + float((cx * sg) @ s) + float((cs * rs) @ rb)
    m = np.abs(al).max()
    if not m > 0: return None
    al, be = al / m, be / m; sm = (np.abs(al) < 1e-9) & (al != 0) # ごく小さい係数は境界で外す
    if (sm & (np.where(al > 0, up, -lo) >= INF)).any(): return None
    be -= float((al * np.where(al > 0, up, lo))[sm].sum()); al[sm] = 0; return al, be - 1e-9 * max(1, abs(be))
def asum(d): return (d[2][0], d[2][1], d[3]) if d[0] == "sum" or d[0] == "int" else None
def cands(x, lo, up, dj, ng, nk, nd):
    r = [(k, asum(d), d[0] + " " + d[1]) for k, d, _ in sugg_groups(x, lo, up, ng) if d[0] != "gub"] + [(k, asum(d), "D") for _, k, d in disj(x, lo, up)[:nd]]
    for k, d, _ in sugg_clq(x, lo, up, dj, nk): J, w, r0 = ones(d[2]); r.append((k, (J.astype(np.int64), w, float(w @ x[J])), "クリーク " + d[1]))
    return [(k, (J, w, v), t) for k, (J, w, v), t in r if min(fr(v), 1 - fr(v)) > 1e-5]
def ecut(z, x, dj, bas, lo, up, y0):
    R0 = h.getNumRow(); out = dict(single=[], rounds={}); loc = (lo > lo0 + 1e-9).any() or (up < up0 - 1e-9).any(); x_, dj_, bas_ = x, dj, bas
    def best(x, dj, bas, zz): # 候補を両側解いて、小さい側の順に
        h.setBasis(bas); C_ = []
        for k, q, t in cands(x, lo, up, dj, 15, 15, 10): C_.append((probe(zz, ("sum", t, (q[0], q[1]), q[2]), bas, lo, up, n), k, q, t))
        C_.sort(key=lambda e: -min(e[0])); return C_
    B0 = best(x, dj, bas, z); out["cand"] = [[e[3], e[0][0] / GAP, e[0][1] / GAP] for e in B0]; mb = min(B0[0][0]) / GAP if B0 else 0.0; out["best"] = mb
    def add(al, be): J = np.flatnonzero(al); h.addRow(be, INF, len(J), J.astype(np.int32), al[J])
    def duals(C_, bas, k): # 上位 k 本の離接の両側の双対
        r = []
        for g_, _, (J, w, v), t in C_[:k]:
            if min(g_) <= 1e-3 * GAP: break
            h.setBasis(bas); s0 = side_dual(J, w, -INF, math.floor(v)); h.setBasis(bas); s1 = side_dual(J, w, math.ceil(v), INF); r.append((g_, t, s0, s1, (J, w, v)))
        return r
    DU = duals(B0, bas, 10); out["onesided"] = sum(d[2] is None or d[3] is None for d in DU)
    for q_, (g_, t, s0, s1, (J, w, v)) in enumerate(DU[:5]):
        if s0 is None or s1 is None: continue
        e = dict(t=t, br=min(g_) / GAP)
        for nm in (1, 2):
            for tag, l, u in (("節", lo, up),) + ((("大域", lo0, up0),) if loc else ()):
                c = dcut(s0, s1, x, l, u, nm, (dj, y0))
                if c is None: continue
                h.setBasis(bas); add(*c); e[f"{tag}{nm}"] = (solve(z, True)[0] - z) / GAP; e[f"nz{tag}{nm}"] = int((c[0] != 0).sum()); h.deleteRows(1, np.array([R0], dtype=np.int32))
                if q_ == 0: # 検算: 両側の LP で α x の最小が β 以上か (負なら誤り)
                    h.changeColsCost(n, np.arange(n, dtype=np.int32), c[0]); mv = []; h.setOptionValue("objective_bound", INF)
                    if tag == "大域": h.changeColsBounds(n, np.arange(n, dtype=np.int32), lo0, up0)
                    for a, b in ((-INF, math.floor(v)), (math.ceil(v), INF)):
                        h.addRow(a, b, len(J), np.asarray(J, np.int32), np.asarray(w, float)); h.run()
                        if h.getModelStatus() == highspy.HighsModelStatus.kOptimal: mv.append(h.getInfo().objective_function_value - lp.offset_ - c[1])
                        h.deleteRows(1, np.array([R0], dtype=np.int32))
                    h.changeColsCost(n, np.arange(n, dtype=np.int32), cost); h.changeColsBounds(n, np.arange(n, dtype=np.int32), lo, up); h.setOptionValue("objective_bound", CUT); e[f"chk{tag}{nm}"] = min(mv) if mv else None
        out["single"].append(e)
    for tag, l, u in (("節", lo, up),) + ((("大域", lo0, up0),) if loc else ()): # 3 周。上位 10 本の離接から、2 つの正規化のカットを全部足す
        zz, xx, djj, bb, yy = z, x, dj, bas, y0; C_ = B0; tr = []; pv = {e[1]: min(e[0]) for e in B0}; corr = []
        for it in range(3):
            if time.time() - T0 > WALL * 2: break
            m_ = 0
            for g_, t, s0, s1, q in (DU if it == 0 else duals(C_, bb, 10)):
                if s0 is None or s1 is None:
                    o = s1 if s0 is None else s0
                    if o is not None: J, w, v = q; h.addRow(*((math.ceil(v), INF) if s0 is None else (-INF, math.floor(v))), len(J), np.asarray(J, np.int32), np.asarray(w, float)) if not loc or tag == "節" else None; m_ += 1
                    continue
                for nm in (1, 2):
                    c = dcut(s0, s1, xx, l, u, nm, (djj, yy))
                    if c is not None: add(*c); m_ += 1
            if not m_: break
            b2 = h.getBasis(); nr_ = h.getNumRow(); b2.col_status = bb.col_status; b2.row_status = list(bb.row_status) + [highspy.HighsBasisStatus.kBasic] * (nr_ - len(bb.row_status)); b2.valid = True; h.setBasis(b2); zn, st_ = solve(zz, True); tr.append([(zn - z) / GAP, m_])
            if st_ != "opt": break
            zz = zn; S_ = h.getSolution(); xx, djj, bb = np.array(S_.col_value), np.array(S_.col_dual), h.getBasis(); yy = np.array(S_.row_dual)
            if it < 2 and mode == "ecut":
                C_ = best(xx, djj, bb, zz); tr[-1].append(min(C_[0][0]) / GAP if C_ else 0.0); corr += [[pv[e[1]] / GAP, min(e[0]) / GAP] for e in C_ if e[1] in pv]; pv.update({e[1]: min(e[0]) for e in C_})
        out["rounds"][tag] = tr; out["corr_" + tag] = corr
        if h.getNumRow() > R0: h.deleteRows(h.getNumRow() - R0, np.arange(R0, h.getNumRow(), dtype=np.int32))
    return out
def rowof(d): # 候補の式を (J, w, 今の値) に。「one」の今の値は呼ぶ側で
    if d[0] == "col": return np.array([d[2]], np.int64), np.ones(1), float(d[3])
    if d[0] == "one": J, w, _ = ones(d[2]); return J.astype(np.int64), np.asarray(w, float), None
    return np.asarray(d[2][0], np.int64), np.asarray(d[2][1], float), float(d[3])
def strength(nd, T_, z, x, dj, y0, bas, lo, up, opt): # 木の中で: 片側が閉じた候補の不等式 (oc = 列だけ、o = 全種類) と、試した両側の双対から作るカット (e = 効いたものを全部残す、e3 = 双対の大きい 3 本)。返すもの: (新しい z か None = 閉じた, 基底, lo, up, 足した手間の反復, [片側の数, 残したカットの数])
    full = CUT - z; cl = lambda v: v >= full * (1 - 1e-9); i_ = stat["iters"]; k1 = 0; CU = []
    if any(cl(e[1][0]) and cl(e[1][1]) for e in T_): return None, bas, lo, up, 0, [0, 0]
    e_ = next((o for o in opt if o in ("e", "e3")), None)
    if e_:
        it_, lp_ = stat["iters"], stat["lps"]
        for _, g, k, d, _s in sorted([e for e in T_ if not cl(e[1][0]) and not cl(e[1][1])], key=lambda e: -min(e[1]))[:10]:
            if min(g) <= 1e-3 * GAP: break
            J, w, v = rowof(d); v = float(w @ x[J]) if v is None else v
            if min(fr(v), 1 - fr(v)) < 1e-5: continue
            h.setBasis(bas); s0 = side_dual(J, w, -INF, math.floor(v)); h.setBasis(bas); s1 = side_dual(J, w, math.ceil(v), INF)
            if s0 is None or s1 is None: continue
            CU += [c for c in (dcut(s0, s1, x, lo, up, q_, (dj, y0)) for q_ in (1, 2)) if c is not None]
        stat["iters"], stat["lps"] = it_, lp_ # 双対は試しでもう手元にある分なので、手間に数えない
    for _, g, k, d, _s in T_:
        if cl(g[0]) != cl(g[1]) and ("o" in opt or "oc" in opt and d[0] == "col"): c = child(nd, d, int(cl(g[0])), lo, up, g, bas, 0); nd.ch, nd.rows = c.ch, c.rows; k1 += 1
    if not k1 and not CU: return z, bas, lo, up, 0, [0, 0]
    keys = []
    for al, be in CU: J = np.flatnonzero(al); DEF[ky := ("cut", len(DEF))] = (J.astype(np.int32), al[J]); keys.append((ky, be, INF))
    old = nd.rows; nd.rows = old + tuple(keys); nd.bas = bas; lo, up, bad = load(nd)
    if bad: return None, bas, lo, up, 0, [k1, 0]
    zn, st = solve(z, True)
    if st == "cut": return None, bas, lo, up, stat["iters"] - i_, [k1, 0]
    b = h.getBasis(); nr = h.getNumRow(); m_ = len(keys); y = np.abs(np.array(h.getSolution().row_dual)[nr - m_:]) if m_ else np.zeros(0); kp = [i for i in range(m_) if y[i] > 1e-11]
    if e_ == "e3" and len(kp) > 3: kp = sorted(sorted(kp, key=lambda i: -y[i])[:3])
    dr = [nr - m_ + i for i in range(m_) if i not in set(kp)]
    if dr: h.deleteRows(len(dr), np.array(dr, dtype=np.int32)); nd.rows = old + tuple(keys[i] for i in kp); solve(z, True)
    return max(z, zn) if st == "opt" else z, h.getBasis(), lo, up, stat["iters"] - i_, [k1, len(kp)]
def efree(z, x, dj, bas, lo, up, y0, R): # 試した候補の両側の LP の双対だけから作るカット (1 周)。R = 列の候補の (積, 両側の伸び, 鍵, d, 点)
    R0 = h.getNumRow(); loc = (lo > lo0 + 1e-9).any() or (up < up0 - 1e-9).any(); full = CUT - z; E_ = []; it0 = stat["iters"]
    for _, g, k, d, _s in R: E_.append((g, ("列", np.array([d[2]], np.int64), np.ones(1), float(d[3]))))
    h.setBasis(bas)
    for k, q_, t in cands(x, lo, up, dj, 15, 15, 10): E_.append((probe(z, ("sum", t, (q_[0], q_[1]), q_[2]), bas, lo, up, n), (t, *q_)))
    cl = lambda v: v >= full * (1 - 1e-9); one = [(g, e) for g, e in E_ if cl(g[0]) != cl(g[1])]; two = [(g, e) for g, e in E_ if not cl(g[0]) and not cl(g[1])]; kd = lambda e: "列" if e[0] == "列" else "D" if e[0] == "D" else e[0].split()[0]
    cnt = {}
    for g, e in E_: c = cnt.setdefault(kd(e), [0, 0, 0]); c[0] += 1; c[1] += cl(g[0]) != cl(g[1]); c[2] += cl(g[0]) and cl(g[1])
    out = dict(loc=bool(loc), cnt=cnt, oneg=[round(min(g) / GAP, 6) for g, _ in one], arms={}); DU = {}; stat["fr"] = stat.get("fr", 0) + 1
    def add1(g, e): _, J, w, v = e; a, b = (math.ceil(v), INF) if cl(g[0]) else (-INF, math.floor(v)); h.addRow(a, b, len(J), np.asarray(J, np.int32), np.asarray(w, float))
    def du(g, e):
        if id(e) not in DU: _, J, w, v = e; h.setBasis(bas); s0 = side_dual(J, w, -INF, math.floor(v)); h.setBasis(bas); DU[id(e)] = (s0, side_dual(J, w, math.ceil(v), INF))
        return DU[id(e)]
    pr = lambda g: max(g[0], EPS) * max(g[1], EPS); cols = [q_ for q_ in two if q_[1][0] == "列"]
    for nm, src, o1 in (("片側", [], True), ("列", cols, False), ("全種類", two, False), ("全種類+片側", two, True)):
        if time.time() - T0 > WALL * 2: break
        b = max(two if nm != "列" else cols, key=lambda e: pr(e[0]), default=None); top = sorted(src, key=lambda e: -min(e[0]))[:10]; CU = []
        for g, e in top:
            if min(g) <= 1e-3 * GAP: break
            s0, s1 = du(g, e)
            if s0 is None or s1 is None: continue
            for norm in (1, 2):
                c = dcut(s0, s1, x, lo, up, norm, (dj, y0))
                if c is not None: CU.append(c)
        ONE = one if o1 else []
        if not CU and not ONE: out["arms"][nm] = None; continue
        for al, be in CU: J = np.flatnonzero(al); h.addRow(be, INF, len(J), J.astype(np.int32), al[J])
        for g, e in ONE: add1(g, e)
        m_ = h.getNumRow() - R0; b2 = h.getBasis(); b2.col_status = bas.col_status; b2.row_status = list(bas.row_status) + [highspy.HighsBasisStatus.kBasic] * m_; b2.valid = True; h.setBasis(b2); i_ = stat["iters"]; zn, st_ = solve(z, True); r = dict(m=m_, nz=float(np.mean([np.count_nonzero(c[0]) for c in CU])) if CU else None, gain=(zn - z) / GAP, it=stat["iters"] - i_, bmin=max((min(g) for g, _ in src), default=0) / GAP)
        if b is not None: # 同じ分枝 (積が一番の、両側とも開いた候補) の両側の伸びが、カットを足すとどれだけ上がるか
            r["b0"] = [v / GAP for v in b[0]]
            if st_ == "opt": g_ = probe(z, ("sum", "", (b[1][1], b[1][2]), b[1][3]), h.getBasis(), lo, up, n); r["b1"] = [max(u, v) / GAP for u, v in zip(b[0], g_)]
            else: r["b1"] = [full / GAP] * 2
        out["arms"][nm] = r; h.deleteRows(m_, np.arange(R0, R0 + m_, dtype=np.int32)); h.setBasis(bas)
    out["it"] = stat["iters"] - it0; return out
def piv(d): # 候補の離接を (列, 係数, 今の値) に
    if d[0] == "col": return np.array([d[2]]), np.ones(1), d[3]
    if d[0] == "one": J, w, _ = ones(d[2]); return J, w, None
    return d[2][0], d[2][1], d[3]
ROWS = None
def rowsR(x, lo, up, K): # R: もう LP にある行で、自由な列が整数だけ・約せば整数係数・左辺が分数のもの。行の番号 < m0 は元の行、以上はカットの行。木で足した和の行は除く
    global ROWS
    if ROWS is None: # 根で 1 回だけ作る (大域の境界で固定の列は除く)
        LL = h.getLp(); aa = LL.a_matrix_; N_ = (sp.csc_matrix if aa.format_ == highspy.MatrixFormat.kColwise else sp.csr_matrix)((np.array(aa.value_), np.array(aa.index_), np.array(aa.start_)), shape=(LL.num_row_, n)).tocsr(); S_ = []
        for i in range(len(ROOTB.row_status)):
            J, a = N_.indices[N_.indptr[i]:N_.indptr[i + 1]], N_.data[N_.indptr[i]:N_.indptr[i + 1]]; k = free[J]; J, a = J[k], a[k]
            if len(J) < 2 or not isint[J].all(): continue
            s = a / np.abs(a).min(); q = next((t for t in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 20, 60) if np.abs(s * t - np.round(s * t)).max() < 1e-7 and np.abs(s * t).max() <= 1e5), None)
            if q is None: continue
            r = np.round(s * q); r /= np.gcd.reduce(np.abs(r).astype(np.int64)); o = np.argsort(J); S_.append((i, J[o].astype(np.int64), r[o]))
        ROWS = (S_, mat([(J, w) for _, J, w in S_]))
    S_, MR = ROWS
    if not S_: return [], [0, 0]
    v = MR @ x; f = np.abs(v - np.round(v)); nf = (MR != 0).astype(float) @ (((np.abs(x - np.round(x)) > 1e-6) & isint) * 1.0); ok = np.flatnonzero((f > 1e-4) & (nf >= 2)); ok = ok[np.argsort(-(f * np.sqrt(nf))[ok], kind="stable")]
    return [(("sum", S_[i][1].tobytes(), S_[i][2].tobytes()), ("sum", "R" if S_[i][0] < m0 else "Rカット", (S_[i][1], S_[i][2]), float(v[i]))) for i in ok[:K]], [int(sum(S_[i][0] < m0 for i in ok)), int(sum(S_[i][0] >= m0 for i in ok))]
NR = [0, 0]
RW = None
def rounds(x, lo, up, cap=300): # 丸め: 行 (元の行とカット) の整数の列の係数を δ で割って丸めた式 π_j = round(a_j/δ)。δ は、LP の値が境界でない整数の列の |a_j|。双対が 0 でない行から順に cap 本まで
    global RW
    if RW is None:
        LL = h.getLp(); aa = LL.a_matrix_; RW = (sp.csc_matrix if aa.format_ == highspy.MatrixFormat.kColwise else sp.csr_matrix)((np.array(aa.value_), np.array(aa.index_), np.array(aa.start_)), shape=(LL.num_row_, n)).tocsr()
    yy = np.abs(np.array(h.getSolution().row_dual))[:RW.shape[0]]; ins = isint & (x > lo + 1e-6) & (x < up - 1e-6); nf = (RW != 0).astype(float) @ (ins & (np.abs(x - np.round(x)) > 1e-6)).astype(float); out = []; seen = set()
    for i in np.lexsort((-nf, yy <= 1e-9)):
        if nf[i] < 1: continue
        J, a = RW.indices[RW.indptr[i]:RW.indptr[i + 1]], RW.data[RW.indptr[i]:RW.indptr[i + 1]]; k = isint[J] & free[J]; J, a = J[k], a[k]; o = np.argsort(J); J, a = J[o], a[o]
        if len(J) < 2: continue
        ds = np.unique(np.round(np.abs(a[ins[J]]), 9)); ds = ds[np.unique(np.linspace(0, len(ds) - 1, 12).round().astype(int))] if len(ds) > 12 else ds
        for d in ds:
            w = np.round(a / d); m_ = w != 0; K, w = J[m_], w[m_]
            if len(K) < 2 or np.abs(w).max() > 1e5: continue
            w = w / np.gcd.reduce(np.abs(w).astype(np.int64)); w = w * np.sign(w[0]); v = float(w @ x[K]); ky = (K.tobytes(), w.tobytes())
            if min(fr(v), 1 - fr(v)) < 1e-4 or ky in seen: continue
            seen.add(ky); q = a[m_] / w; t = "行そのもの" if m_.all() and np.ptp(q) < 1e-7 * np.abs(q).max() else "係数1" if (np.abs(w) == 1).all() else "丸め"
            out.append((("sum", K.astype(np.int64).tobytes(), w.tobytes()), ("sum", "丸め/" + t + f"/{len(K)}/{len(J)}/{int(np.abs(w).max())}", (K.astype(np.int64), w), v)))
            if len(out) >= cap: return out
    return out
def allcands(x, dj, lo, up, nc, ng, nk, nd, nr, extra=()): # 全種類の候補と軽い点数。LP (節の最適基底) が載っている間に呼ぶ
    LR, NR[:] = rowsR(x, lo, up, nr)
    L_ = [(k, d) for k, d, _ in sugg_cols(x, lo, up, nc)] + LR + [(k, d) for k, d, _ in (sugg_groups(x, lo, up, ng) if ng else []) if d[0] != "gub"] + [(k, d) for k, d, _ in (sugg_clq(x, lo, up, dj, nk) if nk else [])] + [(k, d) for _, k, d in (disj(x, lo, up)[:nd] if nd else [])] + list(extra)
    LL = h.getLp(); aa = LL.a_matrix_; N_ = (sp.csc_matrix if aa.format_ == highspy.MatrixFormat.kColwise else sp.csr_matrix)((np.array(aa.value_), np.array(aa.index_), np.array(aa.start_)), shape=(LL.num_row_, n)).tocsr(); NT = N_.T.tocsr(); S_ = h.getSolution(); rv, rd = np.array(S_.row_value), np.array(S_.row_dual); l, u = np.array(LL.row_lower_), np.array(LL.row_upper_)
    bv = np.asarray(h.getBasicVariables()[1]); nb = highspy.HighsBasisStatus.kBasic; Bs = h.getBasis(); cN = np.array([s != nb for s in Bs.col_status]) & (up > lo + 1e-9); rN = np.array([s != nb for s in Bs.row_status]) & (u > l + 1e-9); fixr = np.array([s != nb for s in Bs.row_status])
    cU, rU = up - x < x - lo, np.abs(u - rv) < np.abs(rv - l); out = []; seen = set(); BC = np.flatnonzero(bv >= 0)
    for k, d in L_:
        J, w, v = piv(d); ky = (np.asarray(J, np.int64).tobytes(), np.asarray(w, float).tobytes(), d[3].tobytes() if d[0] == "one" else b"")
        if ky in seen: continue
        seen.add(ky); v = float(w @ x[J]) if v is None else v; f = fr(v); pi = np.zeros(n); pi[J] = w; cb = np.zeros(len(bv)); cb[BC] = pi[bv[BC]]
        y = np.asarray(h.getBasisTransposeSolve(cb)[1]) # 罰金: 双対単体法の 1 歩ぶんの下界の伸び (被約費用 ÷ 単体表の行の係数の最小 × 破れ)
        a = pi - NT @ y; a[~cN] = 0; b = np.where(rN, y, 0.0) # π x = 定数 + Σ a_j x_j + Σ b_i r_i (非基底)
        va, vb = np.where(cU, -a, a), np.where(rU, -b, b); R_ = []
        for sgn, viol in ((-1, f), (1, 1 - f)):
            q = [np.abs(dd[m_]) / np.abs(vv[m_]) for vv, dd in ((va, dj), (vb, rd)) for m_ in [sgn * vv > 1e-9]]; t = min([float(e.min()) for e in q if len(e)] or [INF]); R_.append(min(viol * t, CUT - z0) / GAP)
        nw = float(np.sqrt((w * w).sum()))
        if d[0] == "col": s2 = [[d[2]], [d[2] + n]] if isbin[d[2]] else None
        elif d[0] == "one": s2 = [d[2], d[3]]
        else: s2 = [J, []] if math.floor(v) == 0 and isbin[J].all() and (w > 0).all() else None
        pr = [CQ.propagate(M, Mc, rlo, rup, lo, up, isint, np.asarray(L2, np.int64), n, None, None) if len(L2) else 0 for L2 in s2] if s2 else [0, 0]; hs = hist2.get(k)
        out.append((k, d, dict(f=min(f, 1 - f), dep=min(f, 1 - f) / nw, pen=R_, pr=pr, row=int(d[0] != "col"), hs=[hs[0] / hs[2], hs[1] / hs[2]] if hs else None)))
    return out
def light(AC): # 罰金 (積) の順 (mix の「選ぶ」側の 18 問で最良だった点数。1.3 節)
    return sorted(AC, key=lambda e: -max(e[2]["pen"][0], 1e-9) * max(e[2]["pen"][1], 1e-9))
hist2 = {} # 候補の鍵 -> 両側の伸びの和と回数 (この木の前の節)
def learn2(k, g_): w = hist2.setdefault(k, [0.0, 0.0, 0]); w[0] += g_[0] / GAP; w[1] += g_[1] / GAP; w[2] += 1
def kind(d): return d[1] if d[1:] and str(d[1]).startswith("丸め/") else "列" if d[0] == "col" else "クリーク" + ("全体" if not len(d[3]) else "半分") if d[0] == "one" else d[1] if d[1] in ("D", "R", "Rカット") else "和の全部" if d[1].endswith("全部") else "整数の和" if d[0] == "int" else "和の一部"
import zlib
def kid(k): return zlib.crc32(repr([a if isinstance(a, (str, int)) else a.hex() for a in k]).encode())
def prod(g): return max(g[0], EPS) * max(g[1], EPS)
def learn(q, d, g, s):
    w = hist.setdefault(q, [0.0, 0]); f = s.get("s", 1.0) if d[0] != "col" else min(fr(d[3]), 1 - fr(d[3]))
    w[0] += math.sqrt(prod(g)) / GAP / max(f if d[0] == "col" else 1.0, 1e-6); w[1] += 1
DEF = {} # 木で足した行: 鍵 -> (列, 係数)。LP には、いまの節の道の上にある行だけを載せる
def load(nd):
    lo, up = lo0.copy(), up0.copy(); rows = {}; R0 = len(ROOTB.row_status); k = h.getNumRow() - R0
    for j, a, b in nd.ch: lo[j] = max(lo[j], a); up[j] = min(up[j], b)
    for i, a, b in nd.rows: r = rows.get(i, (-INF, INF)); rows[i] = (max(r[0], a), min(r[1], b))
    h.changeColsBounds(n, np.arange(n, dtype=np.int32), lo, up)
    if k > 0: h.deleteRows(k, np.arange(R0, R0 + k, dtype=np.int32))
    for ky, (a, b) in rows.items(): J, w = DEF[ky]; h.addRow(a, b, len(J), J, w) # 並びは道で初めて出た順なので、親の基底の行の並びの続きになる
    b = nd.bas; k = h.getNumRow() - len(b.row_status)
    if k > 0: b2 = h.getBasis(); b2.col_status = b.col_status; b2.row_status = list(b.row_status) + [highspy.HighsBasisStatus.kBasic] * k; b2.valid = True; b = b2
    h.setBasis(b); return lo, up, (lo > up).any() or any(a > b for a, b in rows.values())
def child(nd, d, side, lo, up, g, bas, idn):
    c = Node(); c.depth = nd.depth + 1; c.id = idn; c.lb = nd.lb + g[side]; c.bas = bas; c.ch = nd.ch; c.rows = nd.rows; c.pv = nd.pv + ((np.asarray(piv(d)[0]), np.asarray(piv(d)[1], float)),) if PAR else ()
    if d[0] in ("col", "gub"): c.ch = nd.ch + sides(d, lo, up)[side]
    elif d[0] == "one":
        c.ch = nd.ch + tuple(zero(d[2] if side == 0 else d[3]))
        if side == 1: J, w, r0 = ones(d[2]); ky = ("1", d[2].tobytes()); DEF[ky] = (J, w); c.rows = nd.rows + ((ky, r0, INF),)
    else:
        J, w = d[2]; ky = (J.tobytes(), w.tobytes()); DEF[ky] = (np.asarray(J, dtype=np.int32), np.asarray(w, float)); c.rows = nd.rows + ((ky, -INF, math.floor(d[3])) if side == 0 else (ky, math.ceil(d[3]), INF),)
    return c
BASEW = None
def rowwt(keys): # 行の重さ: (非零 + 行の数) の、木で足す前に対する比
    global BASEW
    if BASEW is None: BASEW = float(h.getNumNz() - sum(len(DEF[k][0]) for k in keys) + len(ROOTB.row_status))
    return 1 + sum(len(DEF[k][0]) + 1 for k in keys) / BASEW
def newrow(d): # この分枝で LP に足す行の鍵と長さ (1 列なら None)
    return (("1", d[2].tobytes()), len(d[2])) if d[0] == "one" else None if d[0] in ("col", "gub") else ((d[2][0].tobytes(), d[2][1].tobytes()), len(d[2][0]))
def cost_t(d, keys, own, tab): # 分けた後の 1 節の LP の手間の予測: この節の反復 × 足した行の数ごとの実測の平均の比 × 行の重さ
    w = rowwt(keys); r = newrow(d); k = len(keys)
    if r is None or r[0] in keys: return own * w
    a, b = tab.get(k), tab.get(k + 1); q = min(max((b[0] / b[1]) / (a[0] / a[1]), 0.5), 2.0) if a and b and min(a[1], b[1]) >= 5 and a[0] > 0 else 1.0
    return own * q * (w + (r[1] + 1) / BASEW)
def heavy(z, bas, C10, lo, up): # 道の行を全部載せた LP と、効いていない (基底の) 道の行を外した LP で、同じ 10 本の列を両側試したときの [反復, 秒, 伸びの和]
    R0 = len(ROOTB.row_status); st_ = list(bas.row_status); kb = highspy.HighsBasisStatus.kBasic; off = [i for i in range(R0, len(st_)) if st_[i] == kb]; r = []
    for cut in (0, 1):
        q = highspy.Highs(); q.silent()
        for k, v in dict(solver="simplex", simplex_strategy=1, threads=1, presolve="off", random_seed=seed, parallel="off", objective_bound=CUT, simplex_iteration_limit=ITLIM).items(): q.setOptionValue(k, v)
        q.passModel(h.getLp()); b2 = h.getBasis(); b2.col_status = bas.col_status; b2.row_status = st_; b2.valid = True
        if cut and off: q.deleteRows(len(off), np.array(off, dtype=np.int32)); b2.row_status = [v for i, v in enumerate(st_) if i not in set(off)]
        q.setBasis(b2); q.run(); it = 0; gs = 0.0; t_ = time.time()
        for d in C10:
            for j, a, b in [e for s in sides(d, lo, up) for e in s]:
                q.setBasis(b2); q.changeColBounds(j, a, b); q.run(); i = q.getInfo(); it += max(0, i.simplex_iteration_count); ok = q.getModelStatus() == highspy.HighsModelStatus.kOptimal; gs += (min(i.objective_function_value, CUT) - z if ok else CUT - z if q.getModelStatus() in (highspy.HighsModelStatus.kInfeasible, highspy.HighsModelStatus.kObjectiveBound) else 0) / GAP; q.changeColBounds(j, lo[j], up[j])
        r.append([it, round(time.time() - t_, 4), round(gs, 6)])
    return dict(path=len(st_) - R0, off=len(off), all=r[0], cut=r[1])
OBJ = int(os.environ.get("TN_OBJ", "0")) # 1 問で 2 段先まで比べる節の数 (1.13 節)
OF = (cost != 0) & free; OG = None # 目的が整数値だけなら、その刻み
if OBJ and OF.any() and isint[OF].all():
    c_ = np.abs(cost[OF]); q_ = next((t for t in (1, 2, 3, 4, 5, 6, 8, 10, 12, 20, 60, 100, 1000) if np.abs(c_ * t - np.round(c_ * t)).max() < 1e-7 and (c_ * t).max() < 1e9), None); OG = None if q_ is None else float(np.gcd.reduce(np.round(c_ * q_).astype(np.int64))) / q_
OFF = lp.offset_ + float(cost[~free] @ lo0[~free])
def ocos(d, dj): # 式と目的の |cos|: [整数の列の上だけ、連続も込み、被約費用 (行の分を除いた目的) と整数の列の上]
    J, w, _ = piv(d); nw = math.sqrt(float(w @ w)); c = np.where(free, cost, 0.0); f = lambda v, l: round(abs(float(w @ v[J])) / (nw * l), 6) if l > 1e-12 else 0.0
    return [f(c, np.linalg.norm(c[isint])), f(c, np.linalg.norm(c)), f(dj, np.linalg.norm(dj[isint]))]
def flat(dj, bas, lo, up): # 非基底で固定されていない列のうち、被約費用が 0 のものの割合
    k = np.array([v != highspy.HighsBasisStatus.kBasic for v in bas.col_status]) & (up - lo > 1e-9); return round(float((np.abs(dj[k]) < 1e-9 * max(1, np.abs(cost).max())).mean()), 5) if k.any() else 0.0
def nfr(x): return int(((np.abs(x - np.round(x)) > 1e-6) & isint).sum())
def zup(z): return max(0.0, (math.ceil((z - OFF) / OG - 1e-6) * OG + OFF - z)) / GAP if OG else None # 分けなくても切り上げで得られる分
WHY = int(os.environ.get("TN_WHY", "0")) # 丸めが損をする訳 (1.15 節): 1 問で 2 段先まで比べる節の数
def shrink(l, u, l1, u1, z_, dj, x): # 子の節で、行の活動量の伝播 (木で足した行も。5 周まで) と被約費用の固定をした後に、親 (l, u) より範囲が縮んだ整数の列の数と、新しく固定された数
    LL = h.getLp(); aa = LL.a_matrix_; A_ = (sp.csc_matrix if aa.format_ == highspy.MatrixFormat.kColwise else sp.csr_matrix)((np.array(aa.value_), np.array(aa.index_), np.array(aa.start_)), shape=(LL.num_row_, n)).tocoo(); i, j, a = A_.row, A_.col, A_.data; rl, ru = np.array(LL.row_lower_), np.array(LL.row_upper_); l1, u1 = l1.copy(), u1.copy(); pos = a > 0; m_ = LL.num_row_
    room = CUT - z_; k = np.abs(dj) > 1e-7; t = np.where(k, room / np.where(k, np.abs(dj), 1), INF); atl = x - l1 <= u1 - x; s_ = k & atl & isint; u1[s_] = np.minimum(u1[s_], np.floor(l1[s_] + t[s_] + 1e-6)); s_ = k & ~atl & isint; l1[s_] = np.maximum(l1[s_], np.ceil(u1[s_] - t[s_] - 1e-6))
    for _ in range(5):
        lj, uj = l1[j], u1[j]; mn, mx = np.where(pos, a * lj, a * uj), np.where(pos, a * uj, a * lj); fm, fx = np.isfinite(mn), np.isfinite(mx); nm, nx = np.bincount(i, ~fm, m_), np.bincount(i, ~fx, m_); sm, sx = np.bincount(i, np.where(fm, mn, 0), m_), np.bincount(i, np.where(fx, mx, 0), m_)
        rm = np.where(nm[i] - ~fm == 0, sm[i] - np.where(fm, mn, 0), -INF); rx = np.where(nx[i] - ~fx == 0, sx[i] - np.where(fx, mx, 0), INF); hi, lw = ru[i] - rm, rl[i] - rx # a_j x_j <= hi, >= lw
        ub, lb = np.where(pos, hi, lw) / a, np.where(pos, lw, hi) / a; nu, nl = u1.copy(), l1.copy(); I = isint[j]; np.minimum.at(nu, j[I], np.floor(ub[I] + 1e-6)); np.maximum.at(nl, j[I], np.ceil(lb[I] - 1e-6)); ch = (nu < u1 - 1e-6).any() or (nl > l1 + 1e-6).any(); l1, u1 = nl, nu
        if not ch or (l1 > u1 + 1e-6).any(): break
    q = isint & (u - l > 1e-9); return [int((q & ((l1 > l + 1e-6) | (u1 < u - 1e-6))).sum()), int((q & (u1 - l1 < 1e-9)).sum()), int((l1 > u1 + 1e-6).any()), int(q.sum())]
def two(e, L): # 積の 2 段版: 両側で (1 段の伸び + その子の一番の伸びの積の根) を出して掛ける
    return math.prod(max(s_[0] + (math.sqrt(max(s_[3][0], 1e-6) * max(s_[3][1], 1e-6)) if s_[3] else 0.0), 1e-6) for s_ in L)
def look2(nd, d, lo, up, g, bas): # この式で分けた後の、両側の [下界の伸び, 平らさ, 分数の数, 子の一番 (上位 10 本を解いた中、積) の両側の伸び, その式の目的との |cos|]。伸びはこの節の下界から
    r = []
    for sd in (0, 1):
        c = child(nd, d, sd, lo, up, g, bas, -1); l_, u_, bad = load(c); z_, st = (CUT, "cut") if bad else solve(c.lb, True)
        if st != "opt": r.append([(CUT - nd.lb) / GAP, None, None, None, None]); continue
        x = np.array(h.getSolution().col_value); dj = np.array(h.getSolution().col_dual); b_ = h.getBasis(); A_ = light(allcands(x, dj, l_, u_, 40, 30, 30, 20, 40))[:10]
        P_ = [(probe(z_, e[1], b_, l_, u_, n), e[1]) for e in A_]; w = max(P_, key=lambda e: prod(e[0])) if P_ else None
        r.append([(z_ - nd.lb) / GAP, flat(dj, b_, l_, u_), nfr(x), [v / GAP for v in w[0]] if w else [0.0, 0.0], ocos(w[1], dj)[0] if w else None] + ([shrink(lo, up, l_, u_, z_, dj, x), kind(w[1]) if w else None] if WHY else []))
    return r
def score(sc, g, it, avg): # 分枝を選ぶ点数: 積 / 小さい側 (同じなら積) / 伸び ÷ 手間 (積の根 ÷ (この木の節の LP の平均の反復 + この候補の片側の平均の反復)) / 木の大きさの目安
    return prod(g) if sc == "prod" else min(g) + 1e-4 * math.sqrt(prod(g)) if sc == "min" else math.sqrt(prod(g)) / (avg + it / 2 + 1) if sc == "eff" else 1 / phi([max(v, EPS) / GAP for v in g])
def run(kc, kg, order, arm=""):
    hist.clear(); hist2.clear(); root = Node(); root.lb = z0; root.depth = 0; root.ch = (); root.rows = (); root.pv = (); root.par = None; root.id = 0; root.bas = ROOTB
    if h.getNumRow() > len(ROOTB.row_status): h.deleteRows(h.getNumRow() - len(ROOTB.row_status), np.arange(len(ROOTB.row_status), h.getNumRow(), dtype=np.int32))
    DEF.clear(); arm, *opt = arm.split(":"); sc = next((o for o in opt if o in ("min", "eff", "phi", "pt", "mt", "lt")), "prod"); ex_ = [o[1:] for o in opt if o[0] == "-"]; nt = next((int(o) for o in opt if o.isdigit()), 40); res = next((int(o[1:]) for o in opt if o[0] == "c" and o[1:].isdigit()), 0); dmax = next((int(o[1:]) for o in opt if o[0] == "d" and o[1:].isdigit()), 10**9); deep = []; pr_ = []; ob = []; pw = []; wy = []; hv = []; st2 = []; tab = {}; q = [((0, 0), 0, root)]; ids = 0; done = 0; curve = []; rec = []; t1 = time.time(); leaf = math.inf; use = {}; s0 = dict(stat); why = "節の上限"
    while q and done < NODES:
        if time.time() - t1 > WALL: why = "時間"; break
        _, _, nd = heapq.heappop(q)
        if nd.lb >= CUT - 1e-9 * abs(CUT): continue
        lo, up, bad = load(nd)
        if bad: continue
        i0_ = stat["iters"]; z, st = solve(nd.lb, True); iN_ = stat["iters"]; nit_ = iN_ - i0_; stat["nodeit"] = stat.get("nodeit", 0) + nit_
        if st == "cut": continue
        if st == "lim": why = "節の LP"; break
        x = np.array(h.getSolution().col_value); dj = np.array(h.getSolution().col_dual); y0 = np.array(h.getSolution().row_dual); bas = h.getBasis(); C = sugg_cols(x, lo, up, kc); DJ = disj(x, lo, up) if mode in ("dis", "ecut") or arm == "D" else []
        if not C: leaf = min(leaf, z); continue
        AC = allcands(x, dj, lo, up, 40, 30, 30, 20, 40) if mode == "mix" else allcands(x, dj, lo, up, 40, 30, 30, 20, 40, rounds(x, lo, up)) if mode == "rnd" else allcands(x, dj, lo, up, *dict(C=(40, 0, 0, 0, 0), CR=(40, 0, 0, 0, 40), MIX=(40, 30, 30, 20, 40))[arm if nd.depth <= dmax else "C"], rounds(x, lo, up) if "r" in opt else ()) if arm in ("C", "CR", "MIX") else []
        if arm in ("C", "CR", "MIX"): # 全種類を同じ点数で: 軽い点数の上位 40 本を両側とも解く
            A_ = [e for e in light(AC) if not any(kind(e[1]).startswith(o) for o in ex_)]; A_ = [e for z_ in zip_long([e for e in A_ if str(e[1][1]).startswith("丸め/")], [e for e in A_ if not str(e[1][1]).startswith("丸め/")]) for e in z_ if e][:nt] if "h" in opt else A_[:nt] if not res else [e for e in A_ if e[1][0] == "col"][:res] + [e for e in A_ if e[1][0] != "col"][:nt - res]; T_ = []
            avg = (stat["nodeit"] - s0.get("nodeit", 0)) / max(1, done)
            for k, d, s in A_: i_ = stat["iters"]; g = probe(z, d, bas, lo, up, n); T_.append((score(sc, g, stat["iters"] - i_, avg), g, k, d, s))
            C = []; R0_ = len(ROOTB.row_status); rs_ = list(bas.row_status)[R0_:]; ks_ = list(dict.fromkeys(r_[0] for r_ in nd.rows)); own = max(1, stat["iters"] - i0_); e_ = tab.setdefault(len(ks_), [0.0, 0]); e_[0] += own; e_[1] += 1
            if sc in ("pt", "mt", "lt"): # 積 ÷ 手間・小さい側 ÷ 手間・部分木を閉じる手間 log t + G ln φ (小さいほど良い) の符号を逆に
                T_ = [((prod(g) / t_ if sc == "pt" else (min(g) + 1e-4 * math.sqrt(prod(g))) / t_ if sc == "mt" else 1e3 - math.log(t_) - (CUT - z) / GAP * phi([max(v, EPS) / GAP for v in g])), g, k, d, s) for _, g, k, d, s in T_ for t_ in (cost_t(d, ks_, own, tab),)]
            deep.append([nd.depth, len(rs_), sum(v != highspy.HighsBasisStatus.kBasic for v in rs_), stat["iters"] - iN_, nit_, round(rowwt(ks_), 4)] + [[round(v_ / GAP, 7) for v_ in max(L_, key=lambda e: prod(e[1]))[1]] if L_ else None for L_ in ([e for e in T_ if e[3][0] == "col"], [e for e in T_ if e[3][0] != "col"])]) # 後ろの 2 つ = 列の一番・式の一番の両側の伸び
            if PAR and T_: pr_.append([nd.depth] + parallel(T_, nd, lo, up, y0))
            if (done + 1) % HV == 0:
                c_ = [d for _, d, _ in A_ if d[0] == "col"][:10]
                if c_: hv.append([done + 1, nd.depth, heavy(z, bas, c_, lo, up)])
        R = [(prod(g := probe(z, d, bas, lo, up, n)), g, k, d, s) for k, d, s in C]
        Q = [(prod(g := probe(z, d, bas, lo, up, n)), g, k, d, s) for k, d, s in ([] if not kg or mode == "clq" else [(k, d, {"s": 1.0}) for _, k, d in DJ[:kg]] if arm == "D" else sugg_clq(x, lo, up, dj, kg) if arm == "K" else sugg_groups(x, lo, up, kg))]
        if arm in ("C", "CR", "MIX"): R, Q = T_, []
        for _, g, k, d, s in R + Q: learn(k, d, g, s)
        bc = max(R, key=lambda e: e[0]); bg = max(Q, key=lambda e: e[0]) if Q else None; done += 1
        b = bc if order == "bfs" or bg is None or bg[0] <= bc[0] * 1.0001 else bg
        if order == "bfs":
            by = {}
            for e in Q: t = e[3][0] + ("全" if e[3][1].endswith("全部") else ""); by[t] = max(by.get(t, (0, None)), (e[0], [e[1][0], e[1][1], e[3][1]]), key=lambda v: v[0])
            fs = [int((np.abs(v_ - np.round(v_)) > 1e-3).sum()) for v_ in ([MS @ x] if MS is not None else []) + ([MG @ x] if MG is not None else [])]
            rec.append(dict(d=nd.depth, fsum=fs, z=(z - z0) / GAP, nf=int(((np.abs(x - np.round(x)) > 1e-6) & isint).sum()), nc=len(R), ng=len(Q), c=[v / GAP for v in bc[1]], cmin=max(min(e[1]) for e in R) / GAP,
                            g=[v / GAP for v in bg[1]] + [bg[3][0] + " " + bg[3][1]] if bg else None, gmin=max(min(e[1]) for e in Q) / GAP if Q else None, by={t: [v[1][0] / GAP, v[1][1] / GAP, v[1][2]] for t, v in by.items()}))
            if mode == "clq": rec[-1]["clq"], rec[-1]["cphi"] = clqnode(z, x, dj, bas, lo, up, bc); rec[-1]["nfrac"] = getattr(TAB, "nfrac", (0, 0)) if mode == "clq" else None
            if mode == "dis": # 深さの順に 10 本と、残りから等間隔に 10 本。列 10 本・組 10 本の両側の LP の反復も
                rk = list(range(min(10, len(DJ)))) + ([int(v_) for v_ in np.unique(np.linspace(10, len(DJ) - 1, 10).round())] if len(DJ) > 10 else []); dd = []
                for i_ in rk: s_ = stat["iters"]; g_ = probe(z, DJ[i_][2], bas, lo, up, n); dd.append([i_, DJ[i_][0], len(DJ[i_][2][2][0]), DJ[i_][2][3], g_[0] / GAP, g_[1] / GAP, stat["iters"] - s_])
                rec[-1]["dis"] = dd; rec[-1]["nd"] = len(DJ); s_ = stat["iters"]; [probe(z, e[3], bas, lo, up, n) for e in R[:10]]; a_ = stat["iters"]; [probe(z, e[3], bas, lo, up, n) for e in Q[:10]]; rec[-1]["it"] = [(a_ - s_) / max(1, len(R[:10])), (stat["iters"] - a_) / max(1, len(Q[:10]))]
            if mode == "rnd": nr_ = [e for e in AC if kind(e[1]).startswith("丸め/")]; rec[-1]["nrnd"] = len(nr_); AC = [e for e in AC if not kind(e[1]).startswith("丸め/")] + light(nr_)[:40]
            if mode in ("mix", "rnd"):
                rec[-1]["mix"] = []; rec[-1]["nR"] = list(NR)
                for k, d, s in AC: i0 = stat["iters"]; g_ = probe(z, d, bas, lo, up, n); rec[-1]["mix"].append([kind(d), round(g_[0] / GAP, 8), round(g_[1] / GAP, 8), stat["iters"] - i0, s]); learn2(k, g_)
            if mode == "ecut":
                X_ = [(d, k, g_) for g_, d, k in [(probe(z, d, bas, lo, up, n), d, k) for _, k, d in DJ[:10]]]; rec[-1]["hist"] = [["列" if d[0] == "col" else "D" if d[1] == "D" else "組", kid(k), g_[0] / GAP, g_[1] / GAP] for d, k, g_ in [(e[3], e[2], e[1]) for e in R + Q] + X_]
                if done <= 15 and time.time() - T0 < WALL * 2: rec[-1]["F"] = efree(z, x, dj, bas, lo, up, y0, R); h.setBasis(bas)
                if done <= 4 and time.time() - T0 < WALL * 2: rec[-1]["E"] = ecut(z, x, dj, bas, lo, up, y0); h.setBasis(bas)
        if "L" in opt or "P" in opt: # 1 段の点数の上位 5 本を 2 段先まで見て、積の 2 段版 (L)・木の大きさ φ (P) で選ぶ
            nd.lb = z; w_ = sorted(T_, key=lambda e: -e[0])[:5]
            if len(w_) > 1: lk = [look2(nd, e[3], lo, up, e[1], bas) for e in w_]; b = w_[max(range(len(w_)), key=lambda q_: two(w_[q_], lk[q_]) if "L" in opt else 1 / phi([s_[0] + v_ for s_ in lk[q_] for v_ in (s_[3] or [0.0, 0.0])]))]
        if WHY and len(wy) < WHY: # 丸めの一番と、元の種類の一番 (元の種類だけの上位 40 本から) を 2 段先まで。押し出された元の種類の一番も
            isr = lambda d: str(d[1]).startswith("丸め/"); K_ = {id(e[3]) for e in T_}; o_ = [(k, d, s_) for k, d, s_ in light(AC) if not isr(d)][:40]; nd.lb = z; hr = [e for e in T_ if isr(e[3])]; hn = [e for e in T_ if not isr(e[3])]
            if hr:
                load(nd); hp = [(prod(g_ := probe(z, d, bas, lo, up, n)), g_, k, d, s_) for k, d, s_ in o_ if id(d) not in K_]; bp = max(hn + hp, key=lambda e: e[0]); br = max(hr, key=lambda e: e[0]); R_ = lambda e: [kind(e[3]), [v / GAP for v in e[1]], look2(nd, e[3], lo, up, e[1], bas)]
                if math.sqrt(max(bp[0], br[0])) >= 5e-3 * GAP: wy.append([done - 1, nd.depth, len(hr), R_(br), R_(bp), id(bp[3]) not in K_, math.sqrt(max([e[0] for e in hn] or [EPS * EPS])) / GAP])
        oc = ocos(b[3], dj) + (pr_[-1][1][next(q_ for q_, e in enumerate(T_) if e[2] == b[2])][6][2:5] if PAR else []) if OBJ else None
        if OBJ: ob.append([nd.depth, nd.par, (z - z0) / GAP, flat(dj, bas, lo, up), nfr(x), [v / GAP for v in b[1]], oc, kind(b[3]), zup(z), [[kind(e[3]), *(float(f"{v / GAP:.4g}") for v in e[1]), *ocos(e[3], dj), *(pr_[-1][1][q_][6][2:5] if PAR else [])] for q_, e in enumerate(T_)]])
        if {"o", "oc", "e", "e3"} & set(opt):
            full_ = CUT - z; cz = lambda v: v >= full_ * (1 - 1e-9); w_ = [e for e in T_ if not cz(e[1][0]) and not cz(e[1][1])]; b = max(w_, key=lambda e: e[0]) if w_ else b
            zn_, bas, lo, up, ci_, kk_ = strength(nd, T_, z, x, dj, y0, bas, lo, up, opt); w1_ = rowwt(list(dict.fromkeys(r_[0] for r_ in nd.rows))); deep[-1][3] += ci_ * w1_ / max(deep[-1][5], 1e-9); st2.append([done, nd.depth, *kk_, ((CUT if zn_ is None else zn_) - z) / GAP, ci_, round(w1_, 3)])
            if zn_ is None: curve.append((min([e[2].lb for e in q] + [leaf, CUT]) - z0) / GAP); continue
            b = (b[0], [max(z + v, zn_) - nd.lb for v in b[1]], *b[2:]); z = zn_
        kk_ = kind(b[3]); use[kk_] = use.get(kk_, 0) + 1
        for sd in (0, 1):
            c = child(nd, b[3], sd, lo, up, b[1], bas, ids + 1); c.lb = max(c.lb, z); c.par = (done - 1, sd); ids += 1
            if c.lb < CUT - 1e-9 * abs(CUT): heapq.heappush(q, ((c.depth, c.id) if order == "bfs" else (c.lb, -c.depth), c.id, c))
        if OBJ and len(pw) < OBJ: # 同じ節で、目的と平行な一番 (目的か被約費用との |cos| >= 0.5、目的そのものは除く) と平行でない一番を、2 段先まで
            i_ = {id(e): q_ for q_, e in enumerate(T_)}; co = [ocos(e[3], dj) for e in T_]; PV = pr_[-1][1] if PAR else None; sel = {}; done2 = {}; nd.lb = z
            MM = {"係数": [c[0] for c in co], "係数か被約費用": [max(c[0], c[2]) for c in co]} | ({"射影A": [v[6][2] for v in PV], "射影B": [v[6][3] for v in PV], "射影C": [v[6][4] for v in PV]} if PAR else {})
            if math.sqrt(max(prod(e[1]) for e in T_)) >= 5e-3 * GAP:
                for nm_, v_ in MM.items(): # 目的そのもの (|cos| = 1) は除く
                    hi = [q_ for q_, c in enumerate(v_) if 0.5 <= c and co[q_][0] < 1 - 1e-6]; lw = [q_ for q_, c in enumerate(v_) if c < 0.5]
                    if hi and lw: sel[nm_] = [max(hi, key=lambda q_: T_[q_][0]), max(lw, key=lambda q_: T_[q_][0])]
                for q_ in sorted({q_ for v_ in sel.values() for q_ in v_}): e = T_[q_]; done2[q_] = [kind(e[3]), [v / GAP for v in e[1]], co[q_] + (PV[q_][6][2:5] if PAR else []), look2(nd, e[3], lo, up, e[1], bas)]
                if sel: pw.append([done - 1, nd.depth, sel, done2])
        if order != "bfs": curve.append((min([e[2].lb for e in q] + [leaf, CUT]) - z0) / GAP)
    return dict(done=done, open=len(q), why=why if q else "解けた", curve=curve, deep=deep, heavy=hv, **(dict(st2=st2) if st2 else {}), **(dict(obj=ob, pair=pw, og=OG) if OBJ else {}), **(dict(why2=wy) if WHY else {}), **(dict(par=pr_) if PAR else {}), nodes=rec, use=use, secs=round(time.time() - t1, 1), lps=stat["lps"] - s0["lps"], iters=stat["iters"] - s0["iters"], nodeit=stat.get("nodeit", 0) - s0.get("nodeit", 0))
ROOTB = h.getBasis(); base = dict(z0=z0, cut=CUT, n=n, m=m0, rows=h.getNumRow(), ngub=len(gubs), nsum=len(sums), nint=len(ints))
if mode != "tree": emit(arm=mode, **base, **run(40, 40, "bfs"))
else:
    for arm in os.environ.get("TN_ARMS", "C,CR,MIX").split(","): emit(arm=arm, **base, **run(40, 0, "best", arm))
