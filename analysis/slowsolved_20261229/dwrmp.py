"""neos-911970: 列生成を外 (highspy) で行い、集めた列だけの整数問題 (制限付き主問題) で最適解が出るかを見る。
使い方: python dwrmp.py MPS [種]    つなぐ行 = 全部 0-1 の列・係数 1 の行 (割り当て)。残りの連結成分をブロックにする。
平滑化は Wentges (0.8)、始まりの双対は LP 緩和。集約はしない (ブロックごとに列を持つ)。"""
import sys, time, collections
import numpy as np, highspy
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.readModel(sys.argv[1])
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 0
lp = h.getLp(); n, m = lp.num_col_, lp.num_row_
A = lp.a_matrix_; st, ix, va = np.array(A.start_), np.array(A.index_), np.array(A.value_)
assert A.format_ == highspy.MatrixFormat.kColwise
R = collections.defaultdict(list); C = collections.defaultdict(list)
for j in range(n):
    for k in range(st[j], st[j+1]): R[ix[k]].append((j, va[k])); C[j].append((ix[k], va[k]))
c, lo, up = map(np.array, (lp.col_cost_, lp.col_lower_, lp.col_upper_)); rl, ru = np.array(lp.row_lower_), np.array(lp.row_upper_)
I = np.array([v == highspy.HighsVarType.kInteger for v in lp.integrality_])
link = [i for i in range(m) if all(I[j] and a == 1 for j, a in R[i]) and rl[i] == ru[i] == 1]
L = {i: t for t, i in enumerate(link)}
par = list(range(n))
def f(a):
    while par[a] != a: par[a] = par[par[a]]; a = par[a]
    return a
for i in range(m):
    if i not in L:
        for j, _ in R[i]: par[f(j)] = f(R[i][0][0])
g = collections.defaultdict(list)
for j in range(n): g[f(j)].append(j)
B = list(g.values()); print("rows", m, "link", len(link), "blocks", len(B), "sizes", collections.Counter(map(len, B)), flush=True)
inf = highspy.kHighsInf; import os; DBG = os.environ.get("DBG")
def model(cols, cost, rows_l, rows_u, ent, integer, tl=1e9, sd=0):
    q = highspy.Highs(); q.setOptionValue("output_flag", bool(DBG)); q.setOptionValue("threads", 1); q.setOptionValue("time_limit", tl); q.setOptionValue("random_seed", sd); q.setOptionValue("mip_rel_gap", 1e-6)
    p = highspy.HighsLp(); p.num_col_ = len(cost); p.num_row_ = len(rows_l); p.col_cost_ = np.array(cost, float); p.col_lower_ = np.array(cols[0], float); p.col_upper_ = np.array(cols[1], float)
    p.row_lower_ = np.array(rows_l, float); p.row_upper_ = np.array(rows_u, float)
    s, x, v = [0], [], []
    for e in ent: x += [a for a, _ in e]; v += [b for _, b in e]; s.append(len(x))
    p.a_matrix_.format_ = highspy.MatrixFormat.kColwise; p.a_matrix_.start_ = np.array(s); p.a_matrix_.index_ = np.array(x); p.a_matrix_.value_ = np.array(v, float)
    if any(integer): p.integrality_ = [highspy.HighsVarType.kInteger if t else highspy.HighsVarType.kContinuous for t in integer]
    assert q.passModel(p) != highspy.HighsStatus.kError; return q
subs = []
for b in B:
    rs = sorted({i for j in b for i, _ in C[j] if i not in L}); rm = {i: t for t, i in enumerate(rs)}
    subs.append((b, rs, [[(rm[i], a) for i, a in C[j] if i in rm] for j in b]))
def price(k, pi):
    b, rs, ent = subs[k]
    cc = [c[j] - sum(a * pi[L[i]] for i, a in C[j] if i in L) for j in b]
    q = model((lo[b], up[b]), cc, rl[rs], ru[rs], ent, I[b], sd=seed); q.run()
    x = np.array(q.getSolution().col_value); x[I[b]] = np.round(x[I[b]])
    return q.getInfo().mip_dual_bound, x
cols = []; seen = set()
def add(k, x):
    key = (k, tuple(np.round(x, 7)))
    if key in seen: return 0
    seen.add(key); b = B[k]; act = collections.Counter()
    for j, v in zip(b, x):
        if v:
            for i, a in C[j]:
                if i in L: act[L[i]] += a * v
    cols.append((k, float(c[b] @ x), dict(act), x)); return 1
def master(integer, tl=1e9):
    nl = len(link); big = 1e4
    cost = [q[1] for q in cols] + [big] * (2 * nl)
    ent = [list(q[2].items()) + [(nl + q[0], 1)] for q in cols] + [[(i, s)] for s in (1, -1) for i in range(nl)]
    q = model(([0] * len(cost), [inf] * len(cost)), cost, [1] * nl + [1] * len(B), [1] * nl + [1] * len(B), ent, [integer] * len(cols) + [False] * (2 * nl), tl)
    q.run(); return q
h.setOptionValue("solve_relaxation", True); h.run(); pi = np.array(h.getSolution().row_dual)[link]
print("LP", h.getInfo().objective_function_value, "offset", lp.offset_); h.setOptionValue("solve_relaxation", False)
t0 = time.time(); best = -1e99; ctr = pi.copy(); miss = 0; z = 1e99
for it in range(400):
    lb = pi.sum(); new = 0
    for k in range(len(B)):
        d, x = price(k, pi); lb += d; new += add(k, x)
    if lb > best: best = lb; ctr = pi.copy()
    q = master(False); z = q.getInfo().objective_function_value; y = np.array(q.getSolution().row_dual)[:len(link)]
    if it % 10 == 0: print(f"pass {it} lb {best:.4f} z {z:.4f} cols {len(cols)} {time.time()-t0:.1f}s", flush=True)
    if z - best <= 1e-5 * abs(z): break
    miss = 0 if new else miss + 1; a = max(0, 0.8 - 0.2 * miss); pi = a * ctr + (1 - a) * y
print(f"end pass {it} lb {best:.6f} z {z:.6f} cols {len(cols)} {time.time()-t0:.1f}s")
t = time.time(); q = master(True, 60); i = q.getInfo(); print(f"restricted master MIP: obj {i.objective_function_value} bound {i.mip_dual_bound} nodes {i.mip_node_count} {time.time()-t:.2f}s")
