"""tabcut の確かめ: 元の問題の根の LP (前処理なし、HiGHS) でカットを作り、HiGHS の最適解で検査し、伸びを出す: python rawtest.py MPS..."""
import sys, json, time, numpy as np, scipy.sparse as sp, highspy, tabcut
def q(**k):
    h = highspy.Highs()
    for a, b in dict(output_flag=False, threads=1, **k).items(): h.setOptionValue(a, b)
    return h
def one(f):
    h = q(presolve="off", solver="simplex"); h.readModel(f); lp = h.getLp(); n, m = lp.num_col_, lp.num_row_; I = np.array([int(v) == 1 for v in lp.integrality_]) if len(lp.integrality_) else np.zeros(n, bool)
    A = lp.a_matrix_; M = (sp.csc_matrix if A.format_ == highspy.MatrixFormat.kColwise else sp.csr_matrix)((np.array(A.value_), np.array(A.index_), np.array(A.start_)), shape=(m, n)).tocsr(); sg = 1 if lp.sense_ == highspy.ObjSense.kMinimize else -1
    h.changeColsIntegrality(n, np.arange(n, dtype=np.int32), np.zeros(n, np.uint8)); h.run(); b = h.getBasis(); s = h.getSolution(); K = highspy.HighsBasisStatus.kBasic
    B = np.array([j for j, v in enumerate(list(b.col_status) + list(b.row_status)) if v == K]); z0 = h.getInfo().objective_function_value
    d = dict(n=n, m=m, lo=np.array(lp.col_lower_), up=np.array(lp.col_upper_), rlo=np.array(lp.row_lower_), rup=np.array(lp.row_upper_), x=np.array(s.col_value), cut_int=I, A=M, basis=B)
    cuts, st, t = tabcut.generate(d, np.concatenate([s.col_dual, s.row_dual])); g = q(time_limit=20.0, mip_feasibility_tolerance=1e-9, mip_rel_gap=0.0); g.readModel(f); g.run(); x = np.array(g.getSolution().col_value); x[I] = np.rint(x[I]); zs = g.getInfo().objective_function_value
    r = {}
    for ks in ("G", "GL", "GR", "G,RL,R", "GLR,RL"):
        keys = ks.split(",") if "," in ks else list(ks); keys = [k for w in keys for k in (["RL"] if w == "RL" else list(w))]; c = [y for k in keys for y in cuts[k]]
        for J, v, b_, _ in c: h.addRow(-highspy.kHighsInf, float(b_), len(J), J.astype(np.int32), v)
        h.run(); r[ks] = round((h.getInfo().objective_function_value - z0) / (zs - z0 or 1), 4); h.deleteRows(len(c), np.arange(m, m + len(c), dtype=np.int32)); h.setBasis(b)
    v = {k: round(max([float(w @ x[J] - b_) for J, w, b_, _ in c]), 9) if c else None for k, c in cuts.items()}
    print(f.split("/")[-1], n, m, "gap閉", r, "最大の違反", v, {k: {a: b for a, b in st[k].items() if a != "eff"} for k in ("G", "L", "R", "RL")}, flush=True)
for f in sys.argv[1:]: one(f)
