"""1 問を解き、返した解を元の MPS (highspy で読む) の行・境界・整数で確かめる: python3 w.py MPS 時間 スレッド → 最後の行に JSON
viol = 行と境界の違反の最大 (右辺の大きさ max(1, |b|) で割る)、intv = 整数からのずれの最大、dobj = 報告の目的値と計算し直した値の相対差"""
import json, sys, time
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
f, tl, th = sys.argv[1], float(sys.argv[2]), int(sys.argv[3])
m, _, _, _ = bh._read_our_model(Path(f)); t = time.perf_counter(); r = m.solve(None, False, tl, None, None, th); t = time.perf_counter() - t
o = dict(status=r["status"], objective=r["objective"], bound=r["best_bound"], nodes=r["nodes"], time=t, first_solution_time=r.get("first_solution_time"))
if r["x"] is not None:
    import highspy, numpy as np
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f); lp = h.getLp(); A = lp.a_matrix_; n = lp.num_col_; x = np.array(r["x"])[:n]
    s, i, v = np.array(A.start_), np.array(A.index_), np.array(A.value_); col = np.repeat(np.arange(n), np.diff(s)) if len(s) == n + 1 else None
    a = np.bincount(i, v * x[col], minlength=lp.num_row_) if col is not None else np.array([np.dot(v[s[k]:s[k + 1]], x[i[s[k]:s[k + 1]]]) for k in range(lp.num_row_)])
    V = lambda y, l, u: float(max(np.max(np.where(np.isfinite(l), (l - y) / np.maximum(1, np.abs(l)), 0), initial=0), np.max(np.where(np.isfinite(u), (y - u) / np.maximum(1, np.abs(u)), 0), initial=0)))
    with np.errstate(invalid="ignore"): o["viol"] = max(V(a, np.array(lp.row_lower_), np.array(lp.row_upper_)), V(x, np.array(lp.col_lower_), np.array(lp.col_upper_)))
    I = np.array([k == highspy.HighsVarType.kInteger for k in lp.integrality_], bool) if len(lp.integrality_) else np.zeros(n, bool)
    o["intv"] = float(np.max(np.abs(x[I] - np.round(x[I])), initial=0)); z = float(np.dot(lp.col_cost_, x) + lp.offset_); o["dobj"] = abs(z - r["objective"]) / max(1, abs(z))
print(json.dumps(o))
