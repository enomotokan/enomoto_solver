"""LP の実行可能点のどれでも 0 (か上限) の列を 1 回の LP で全部見つける: PYTHONPATH=<highspy> python3 supp.py <問題> <書く所 .json>。目的も暫定解も使わない。
同次化: A x - b τ (行の上下限も τ 倍)、x - lo τ >= t、0 <= t <= 1、τ >= 1、max Σ t。t_j = 0 の列は、どの実行可能点でも下限にある。IPM (crossover なし) で解き、t < 1e-4 を候補とし、
候補の和の最大を元の LP で解いて 0 であることを確かめる (確かめの LP が正なら、値が 0 の列だけ残して繰り返す)。"""
import json, sys, time, highspy, numpy as np, scipy.sparse as sp
from pathlib import Path
W = Path(__file__).resolve().parents[3]; p = sys.argv[1]; t0 = time.time(); inf = highspy.kHighsInf
f = Path(p) if p.endswith(".mps") else W / ".miplib_cache" / f"{p}.mps"
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(f))
if len(sys.argv) > 3: h.setOptionValue('threads', 1); h.setOptionValue('time_limit', 30.0); h.presolve(); lp = h.getPresolvedLp()  # 3 つ目の引数があれば HiGHS の前処理の後で数える (ふつうの前処理で消えない分)
else: lp = h.getLp()
if not lp.num_col_: print(p, '前処理で終わり'); sys.exit()
A = lp.a_matrix_; n, m = lp.num_col_, lp.num_row_
M = sp.csc_matrix((np.array(A.value_), np.array(A.index_), np.array(A.start_)), shape=(m, n)).tocsr(); rl, ru, lo, up = (np.array(v) for v in (lp.row_lower_, lp.row_upper_, lp.col_lower_, lp.col_upper_)); I = np.array([int(t) == 1 for t in lp.integrality_])
s0 = np.where(lo > -1e29, lo, 0.0); q0 = M @ s0; rl = np.where(rl > -1e29, rl - q0, rl); ru = np.where(ru < 1e29, ru - q0, ru); up = np.where(up < 1e29, up - s0, up); lo = np.where(lo > -1e29, 0.0, lo)  # 下限を 0 にずらす
J = np.where(I & (lo == 0) & (up == 1))[0]; k = len(J)
if not k: print(p, '0-1 列なし'); sys.exit()
def solve(c, A, l, u, cl, cu, **o):
    g = highspy.Highs(); g.setOptionValue("output_flag", False); g.setOptionValue("time_limit", 45.0); g.setOptionValue("threads", 1)
    for a, b in o.items(): g.setOptionValue(a, b)
    q = highspy.HighsLp(); A = A.tocsr(); q.num_col_, q.num_row_ = A.shape[1], A.shape[0]; q.col_cost_, q.col_lower_, q.col_upper_, q.row_lower_, q.row_upper_ = c, cl, cu, l, u; q.a_matrix_.format_ = highspy.MatrixFormat.kRowwise; q.a_matrix_.start_, q.a_matrix_.index_, q.a_matrix_.value_ = A.indptr, A.indices, A.data
    g.passModel(q); g.run(); return str(g.getModelStatus()), np.array(g.getSolution().col_value), g.getObjectiveValue()
# 変数 x (0 <= x <= up τ は行)、t、τ
fl, fu = rl > -1e29, ru < 1e29; e = np.ones(k); E = sp.csr_matrix((e, (range(k), J)), shape=(k, n)); T = sp.identity(k, format="csr"); Z = lambda a: sp.csr_matrix((a, k)); col = lambda v: sp.csr_matrix(v.reshape(-1, 1))
cf = np.where((up < 1e29) & ~(I & (up == 1) & (lo == 0)))[0]
P = [sp.hstack([M[fl], Z(fl.sum()), col(-rl[fl])]), sp.hstack([M[fu], Z(fu.sum()), col(-ru[fu])]), sp.hstack([E, -T, sp.csr_matrix((k, 1))]), sp.hstack([E, sp.csr_matrix((k, k)), col(-e)])]
L = [np.zeros(fl.sum()), np.full(fu.sum(), -inf), np.zeros(k), np.full(k, -inf)]; U = [np.full(fl.sum(), inf), np.zeros(fu.sum()), np.full(k, inf), np.zeros(k)]
if len(cf): P.append(sp.hstack([sp.csr_matrix((np.ones(len(cf)), (range(len(cf)), cf)), shape=(len(cf), n)), Z(len(cf)), col(-up[cf])])); L.append(np.full(len(cf), -inf)); U.append(np.zeros(len(cf)))
s, x, v = solve(np.r_[np.zeros(n), -e, 0.0], sp.vstack(P), np.concatenate(L), np.concatenate(U), np.r_[np.where(lo < -1e29, -inf, 0.0), np.zeros(k), 1.0], np.r_[np.full(n, inf), e, inf], solver="ipm", run_crossover="off")
print(p, "同次化", s, "Σt", -v, "/", k, f"{time.time() - t0:.1f}s", flush=True); C = J[x[n:n + k] < 1e-4]; json.dump([int(j) for j in C], open(sys.argv[2], "w"))
for r in range(6):
    c = np.zeros(n); c[C] = -1; s, x, v = solve(c, M, rl, ru, lo, up, solver="ipm", run_crossover="off"); print("確かめ", r, "候補", len(C), s, "和の最大", -v, f"{time.time() - t0:.1f}s", flush=True)
    if -v < 1e-4 or not len(C): break
    C = C[x[C] < 1e-7]
json.dump([int(j) for j in C], open(sys.argv[2], "w"))
