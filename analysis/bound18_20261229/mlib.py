"""小さい実験の道具: MPS を行の辞書で読み、行を足して書く (highspy だけを使う)。"""
import highspy, numpy as np, collections
C = "/home/user/enomoto_solver/.miplib_cache/"
def load(p):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(p if "/" in p else C + p + ".mps"); return h
def arrays(h):
    lp = h.getLp(); A = lp.a_matrix_; n, m = lp.num_col_, lp.num_row_
    integ = np.array([int(t) for t in lp.integrality_]) if len(lp.integrality_) else np.zeros(n, int)
    return dict(n=n, m=m, st=np.array(A.start_), ix=np.array(A.index_), v=np.array(A.value_), integ=integ, lb=np.array(lp.col_lower_), ub=np.array(lp.col_upper_), c=np.array(lp.col_cost_), rl=np.array(lp.row_lower_), ru=np.array(lp.row_upper_), cn=list(lp.col_names_), rn=list(lp.row_names_), sense=lp.sense_)
def rows_of(a):
    cols = np.repeat(np.arange(a["n"]), np.diff(a["st"])); o = np.argsort(a["ix"], kind="stable"); r = a["ix"][o]; p = np.searchsorted(r, np.arange(a["m"] + 1)); cc, vv = cols[o], a["v"][o]
    return [(cc[p[i]:p[i + 1]], vv[p[i]:p[i + 1]]) for i in range(a["m"])]
def lpval(h, **kw):
    """整数条件を外した LP の値"""
    g = highspy.Highs(); g.setOptionValue("output_flag", False)
    for k, v in kw.items(): g.setOptionValue(k, v)
    lp = h.getLp(); lp.integrality_ = []; g.passModel(lp); g.run(); return g.getInfo().objective_function_value, g.modelStatusToString(g.getModelStatus()), g.getRunTime()
