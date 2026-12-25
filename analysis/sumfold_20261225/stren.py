"""前処理の前で畳んだ子の根の結果を、元の問題の締め・固定に使うとどれだけ増えるかの数え (利用者の案。本体には入れない)。

python stren.py パッケージ 作業の置き場 (d/ と 問題.o.cut/) 問題名 公開の最良値 [既定の解の値] [元.mps.gz 解.sol.gz]      (LP は HiGHS)
  土台は前処理の前の問題 (.o.mps)。base = 土台だけの行の伝播。それに次を足して伝播を固定点まで回し、base より増えた分を数える。
  a: 子の前処理・根で締まった和の範囲 (子の前処理が代入で消した列は、値に意味がないので除く)
  b: 引き戻したカット (P-o.mps の足した行)   c: 下界の行 c x >= L (L = 引き戻したカット入りの LP の値)   abc: 全部
  d0/d1: 引き戻したカットのない / ある LP の被約費用と上界による固定 (締めた後の伝播も)。上界より良い解だけが残る
  それぞれ、増えた締めを境界に入れて前処理をやり直したときの (行, 固定でない列, 非零)。引き戻した行そのものは前処理に渡さない。
  解があれば、締めた境界が解を切らないかを見る (d は解の値が上界より良いときだけ意味がある)。1 行 1 つの JSON
"""
import gzip, json, os, subprocess, sys, tempfile
import numpy as np, highspy
from pullback import read, relax, row, INF
pkg, W, n, best = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]); R = os.path.dirname(os.path.abspath(__file__)); D = f'{W}/d/{n}'
inc = float(sys.argv[5]) if len(sys.argv) > 5 and sys.argv[5] != '-' else None
inf = np.inf; fx = lambda v: np.where(v <= -INF, -inf, np.where(v >= INF, inf, v))


def rows_of(h):
    lp = h.getLp(); A = lp.a_matrix_; m, k = lp.num_row_, lp.num_col_; st, ix, v = np.array(A.start_), np.array(A.index_), np.array(A.value_)
    if A.format_ == highspy.MatrixFormat.kColwise: r, c = ix, np.repeat(np.arange(k), np.diff(st))
    else: r, c = np.repeat(np.arange(m), np.diff(st)), ix
    return r, c, v, fx(np.array(lp.row_lower_)), fx(np.array(lp.row_upper_))


def prop(sys_, lo, up, it, cap=200):
    """行の活動量による境界の締めを固定点まで (整数は丸める。連続は幅の 1e-3 より小さい締めをしない)"""
    r, c, v, L, U = sys_; m = len(L); lo, up = lo.copy(), up.copy(); pos = v > 0
    for k in range(cap):
        a, b = np.where(pos, v * lo[c], v * up[c]), np.where(pos, v * up[c], v * lo[c])
        def act(t):
            f = np.isinf(t); return np.bincount(r, np.where(f, 0, t), m), np.bincount(r, f, m)
        (mn, nn), (mx, nx) = act(a), act(b)
        ra = np.where(np.isinf(a), nn[r] - 1, nn[r]) == 0; rb = np.where(np.isinf(b), nx[r] - 1, nx[r]) == 0
        hi = np.where(ra, U[r] - (mn[r] - np.where(np.isinf(a), 0, a)), inf); lw = np.where(rb, L[r] - (mx[r] - np.where(np.isinf(b), 0, b)), -inf)
        nu, nl = np.where(pos, hi / v, lw / v), np.where(pos, lw / v, hi / v); nu, nl = np.nan_to_num(nu, nan=inf, posinf=inf, neginf=-inf), np.nan_to_num(nl, nan=-inf, posinf=inf, neginf=-inf)
        u2, l2 = np.full(len(lo), inf), np.full(len(lo), -inf); np.minimum.at(u2, c, nu); np.maximum.at(l2, c, nl)
        e = 1e-6 * np.maximum(1, np.abs(np.where(np.isfinite(u2), u2, 0))); u2 = np.where(it, np.floor(u2 + 1e-6), u2 + 1e-9 * e / 1e-6)
        l2 = np.where(it, np.ceil(l2 - 1e-6), l2 - 1e-9 * np.maximum(1, np.abs(np.where(np.isfinite(l2), l2, 0))))
        w = np.where(np.isfinite(up - lo), 1e-3 * np.maximum(up - lo, 0), 1e-3); cu = u2 < up - np.where(it, 0.5, np.maximum(w, 1e-6)); cl = l2 > lo + np.where(it, 0.5, np.maximum(w, 1e-6))
        if not (cu.any() or cl.any()): break
        up[cu], lo[cl] = u2[cu], l2[cl]
        t = lo > up; bad = t & (lo > up + 1e-5 * np.maximum(1, np.abs(up)))
        if bad.any(): return lo, up, True
        lo[t] = up[t]
    return lo, up, False


def add(sys_, G, a, b):
    r, c, v, L, U = sys_; k = len(L)
    if not G: return sys_
    return (np.concatenate([r] + [np.full(len(g), k + i) for i, g in enumerate(G)]), np.concatenate([c] + [np.array(list(g), dtype=int) for g in G]),
            np.concatenate([v] + [np.array(list(g.values())) for g in G]), np.append(L, a), np.append(U, b))


def pre(f, tag, env={}):
    e = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}; e.update(OPENBLAS_NUM_THREADS='1', PYTHONPATH=pkg, ENOMOTO_MIP_SUMFOLD_DUMP=tag, **env)
    subprocess.run([sys.executable, '-B', R + '/bounds.py', '--one', f, '300', '1'], env=e, capture_output=True, cwd='/')
    if not os.path.exists(tag + '.p.mps'): return None
    h = read(tag + '.p.mps'); lp = h.getLp(); return h.getNumRow(), int((np.array(lp.col_lower_) < np.array(lp.col_upper_)).sum()), h.getNumNz()


O = read(D + '.o.mps'); lp = O.getLp(); N = O.getNumCol(); S0 = rows_of(O); lo, up = fx(np.array(lp.col_lower_)), fx(np.array(lp.col_upper_)); cost = np.array(lp.col_cost_)
it = np.array([t == highspy.HighsVarType.kInteger for t in lp.integrality_])
P = read(D + '.P-o.mps'); q = P.getLp(); m0 = O.getNumRow(); GB = [dict(zip(map(int, i), map(float, v))) for i, v in (row(P, i) for i in range(m0, P.getNumRow()))]; LB, UB = fx(np.array(q.row_lower_))[m0:], fx(np.array(q.row_upper_))[m0:]
tmp = tempfile.mkdtemp(); from timeline import ND
# 子の締まった和の範囲
F = read(D + '.of.mps').getLp(); C = relax(read(next(f'{W}/{n}.o.cut/{x}' for x in sorted(os.listdir(f'{W}/{n}.o.cut')) if x.endswith('Optimal.mps')))); cl = C.getLp()
pre(D + '.of.mps', tmp + '/c', {**ND, 'ENOMOTO_DISABLE_PARALLELCOLS': '1', 'ENOMOTO_MIP_COMPSPLIT': '0', 'ENOMOTO_MIP_FOLD': '0'})
gone = {int(l.split()[1]) for l in open(tmp + '/c.p.log') if l[0] in 'SPN'} if os.path.exists(tmp + '/c.p.log') else set()
fl, fu, gl, gu = fx(np.array(F.col_lower_)), fx(np.array(F.col_upper_)), fx(np.array(cl.col_lower_)), fx(np.array(cl.col_upper_)); GA, LA, UA = [], [], []; fixed0 = 0
mp = {}
for l in open(D + '.of.map'):
    t = l.split(); mp[int(t[0])] = (float(t[1]), [(int(a), float(b), float(c)) for a, b, c in (x.split(':') for x in t[2:])])
for j in range(len(fl)):
    if j in gone or not (gl[j] > fl[j] + 1e-9 or gu[j] < fu[j] - 1e-9): continue
    s, mem = mp[j]; sh = sum(s * a * d for _, a, d in mem); GA.append({w: s * a for w, a, _ in mem}); LA.append(gl[j] + sh if gl[j] > fl[j] + 1e-9 else -inf); UA.append(gu[j] + sh if gu[j] < fu[j] - 1e-9 else inf); fixed0 += gl[j] == gu[j]


def lpv(h):
    h = relax(h); h.run(); s = h.getSolution(); return h.getInfo().objective_function_value, np.array(s.col_dual)


z0, d0 = lpv(read(D + '.o.mps')); z1, d1 = lpv(P); L = z1 - 1e-6 * max(1, abs(z1)); GC = [{int(j): float(cost[j]) for j in np.nonzero(cost)[0]}]
x = None
if len(sys.argv) > 7:
    Z = read(sys.argv[6]).getLp(); val = {}
    for l in gzip.open(sys.argv[7], 'rt'):
        t = l.split()
        if len(t) >= 2 and t[0] != '=obj=': val[t[0]] = float(t[1])
    x = np.array([val.get(a, 0.0) for a in Z.col_names_]); x[it] = np.round(x[it])
BL, BU, _ = prop(S0, lo, up, it); print(json.dumps(dict(n=n, arm='base', nonfix=int((lo < up).sum()), fixed=int(((BL >= BU) & (lo < up)).sum()), pre=pre(D + '.o.mps', tmp + '/b'), child_bounds=len(GA), child_fixed=int(fixed0), pulled=len(GB), z0=z0, z1=z1,
      cut=None if x is None else int((np.maximum(BL - x, x - BU) > 1e-5).sum()))), flush=True)


def rc(z, d, ub):
    a, b = BL.copy(), BU.copy(); g = ub - z + 1e-6 * max(1, abs(ub))
    p = d > 1e-7; b[p] = np.minimum(b[p], np.where(np.isfinite(lo[p]), lo[p] + g / d[p], inf)); p = d < -1e-7; a[p] = np.maximum(a[p], np.where(np.isfinite(up[p]), up[p] + g / d[p], -inf))
    b[it], a[it] = np.floor(b[it] + 1e-6), np.ceil(a[it] - 1e-6); return a, b


def out(arm, S, a, b, **kw):
    l, u, bad = prop(S, a, b, it); r = dict(n=n, arm=arm, infeasible=bad, fixed=int(((l >= u) & (BL < BU)).sum()), tightened=int(((l > BL + 1e-6) | (u < BU - 1e-6)).sum()), **kw)
    if not bad and r['tightened']:
        H = read(D + '.o.mps'); H.changeColsBounds(N, np.arange(N, dtype=np.int32), np.where(np.isinf(l), -highspy.kHighsInf, l), np.where(np.isinf(u), highspy.kHighsInf, u)); H.writeModel(f'{tmp}/{arm}.mps'); r['pre'] = pre(f'{tmp}/{arm}.mps', f'{tmp}/{arm}x')
    if x is not None: r['cut'] = int((np.maximum(l - x, x - u) > 1e-5).sum())
    print(json.dumps(r), flush=True)


off = lp.offset_
out('a', add(S0, GA, LA, UA), BL, BU); out('b', add(S0, GB, LB, UB), BL, BU); out('c', add(S0, GC, [L - off], [inf]), BL, BU)
out('abc', add(add(add(S0, GA, LA, UA), GB, LB, UB), GC, [L - off], [inf]), BL, BU)
for nm, ub in (('best', best), ('inc', inc)):
    if ub is None: continue
    SU = add(S0, GC, [-inf], [ub - off]); SV = add(add(SU, GB, LB, UB), GC, [L - off], [inf])
    out('d0_' + nm, SU, *rc(z0, d0, ub), ub=ub); out('d1_' + nm, SV, *rc(z1, d1, ub), ub=ub)
