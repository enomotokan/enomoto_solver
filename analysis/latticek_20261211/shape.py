"""markshare 型 (src/mip/latk.rs の detect) に当たらない理由を問題ごとに数える: python shape.py 問題名 ...
行 (等式・不等式)、列 (固定・スラック候補・費用 0 の有限な整数列・それ以外 (費用のある整数列・連続列・無限の上下限)) を数える。"""
import sys
from pathlib import Path
import highspy
import numpy as np

root = Path(__file__).resolve().parents[2]
for name in sys.argv[1:]:
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.readModel(str(root / ".miplib_cache" / f"{name}.mps"))
    lp = h.getLp()
    n, m = lp.num_col_, lp.num_row_
    a = lp.a_matrix_
    start, index, value = np.array(a.start_), np.array(a.index_), np.array(a.value_)
    rl, ru = np.array(lp.row_lower_), np.array(lp.row_upper_)
    cl, cu, c = np.array(lp.col_lower_), np.array(lp.col_upper_), np.array(lp.col_cost_)
    integ = np.array([int(t) != 0 for t in lp.integrality_]) if len(lp.integrality_) else np.zeros(n, bool)
    eq = int(np.sum(rl == ru))
    fixed = slack = intok = other = 0
    why = {}
    for j in range(n):
        if cl[j] == cu[j]:
            fixed += 1
            continue
        nz = value[start[j]:start[j + 1]]
        if len(nz) == 1 and c[j] > 0 and abs(nz[0]) == 1 and np.isfinite(cl[j]):
            slack += 1
            continue
        if integ[j] and c[j] == 0 and np.isfinite(cl[j]) and np.isfinite(cu[j]):
            intok += 1
            continue
        other += 1
        k = ("int" if integ[j] else "cont") + (" cost" if c[j] != 0 else "") + ("" if np.isfinite(cl[j]) and np.isfinite(cu[j]) else " unbounded")
        why[k] = why.get(k, 0) + 1
    print(f"{name}: rows {m} (equalities {eq}, inequalities {m - eq}), cols {n}: fixed {fixed}, slack-like {slack}, "
          f"cost-0 bounded int {intok}, other {other} {why}")
