"""HiGHS の内点法 (交差まで) で解き、双対の証明を元の問題で計り直す: python3 cert.py <mps> <上限の秒> [主双対の許容] [solver] [当方の解の json]
y から落とした費用 d = c - A'y を作り直し、d の符号で境界を選んだ下界 (境界のない側に残る |d| は漏れとして出す) と、主の破れを出す。"""
import sys, json, numpy as np, scipy.sparse as sp, highspy
f, tl = sys.argv[1], float(sys.argv[2]); tol = float(sys.argv[3]) if len(sys.argv) > 3 else 1e-7
h = highspy.Highs(); h.setOptionValue("log_to_console", False); h.readModel(f); lp = h.getLp(); a = lp.a_matrix_
A = sp.csc_matrix((a.value_, a.index_, a.start_), (lp.num_row_, lp.num_col_)) if a.format_ == highspy.MatrixFormat.kColwise else sp.csr_matrix((a.value_, a.index_, a.start_), (lp.num_row_, lp.num_col_)).tocsc()
c, lb, ub, rl, ru = (np.array(v, float) for v in (lp.col_cost_, lp.col_lower_, lp.col_upper_, lp.row_lower_, lp.row_upper_)); I = np.inf
def viol(x):
    r = A @ x; return max(0, (rl - r).max(), (r - ru).max()), max(0, (lb - x).max(), (x - ub).max())
def bound(y, s):
    """落とした費用の下界と、境界のない側の漏れ (最大の |d|、そこの |x d| の和は当方の解があればその x で見積もる)"""
    def part(d, l, u, x):
        b = np.where(d > 0, l, u); ok = np.isfinite(b); return (d[ok] * b[ok]).sum(), np.abs(d[~ok]).max(initial=0), np.abs(d[~ok] * x[~ok]).sum()
    p, q = part(c - A.T @ y, lb, ub, s), part(y, rl, ru, A @ s); return lp.offset_ + p[0] + q[0], max(p[1], q[1]), p[2] + q[2]
if len(sys.argv) > 5:
    z = dict(json.load(open(sys.argv[5]))); z = x = np.array([z[n] for n in lp.col_names_]); print("当方の解: 目的値 %.10f 行の破れ %.2e 境界の破れ %.2e" % (lp.offset_ + c @ x, *viol(x)), flush=True)
for k, v in dict(solver=sys.argv[4] if len(sys.argv) > 4 else "ipx", time_limit=tl, threads=4, primal_feasibility_tolerance=tol, dual_feasibility_tolerance=tol).items(): h.setOptionValue(k, v)
h.run(); s = h.getSolution(); x, y = np.array(s.col_value), np.array(s.row_dual); z = z if len(sys.argv) > 5 else x
print("HiGHS:", h.modelStatusToString(h.getModelStatus()), "%.1f 秒" % h.getRunTime(), "目的値 %.10f 行の破れ %.2e 境界の破れ %.2e" % (lp.offset_ + c @ x, *viol(x)), "双対の下界 %.10f 漏れ %.2e (見積もり %.2e)" % bound(y, z), flush=True)
