import highspy, sys, numpy as np
d = sys.argv[1]
def load(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.readModel(f); return h
def lpv(h):
    h.setOptionValue("solve_relaxation", True); h.run(); return h.getInfo().objective_function_value
a = load(d+"_r1_post.mps"); la = a.getLp()
b = load(d+"_r2_pre.mps"); lb = b.getLp()
print("rows", la.num_row_, lb.num_row_, "cols", la.num_col_, lb.num_col_)
lo_a, up_a = np.array(la.col_lower_), np.array(la.col_upper_)
lo_b, up_b = np.array(lb.col_lower_), np.array(lb.col_upper_)
isint = np.array([int(t) for t in lb.integrality_]) if len(lb.integrality_) else np.zeros(lb.num_col_)
ch = (lo_b > lo_a + 1e-9) | (up_b < up_a - 1e-9)
print("bound changes: int", int((ch & (isint == 1)).sum()), "cont", int((ch & (isint == 0)).sum()))
ncut = lb.num_row_ - la.num_row_
# (1) r2_pre bounds, no cuts
c = load(d+"_r2_pre.mps"); c.deleteRows(ncut, np.arange(la.num_row_, lb.num_row_, dtype=np.int32)); print("pre bounds, no cuts", lpv(c))
# (2) r1_post bounds + cuts
c = load(d+"_r2_pre.mps"); c.changeColsBounds(la.num_col_, np.arange(la.num_col_, dtype=np.int32), lo_a, up_a); print("post1 bounds + cuts", lpv(c))
# (3) only continuous bound changes
lo, up = lo_a.copy(), up_a.copy(); m = ch & (isint == 0); lo[m], up[m] = lo_b[m], up_b[m]
c = load(d+"_r2_pre.mps"); c.deleteRows(ncut, np.arange(la.num_row_, lb.num_row_, dtype=np.int32)); c.changeColsBounds(la.num_col_, np.arange(la.num_col_, dtype=np.int32), lo, up); print("cont changes only, no cuts", lpv(c))
lo, up = lo_a.copy(), up_a.copy(); m = ch & (isint == 1); lo[m], up[m] = lo_b[m], up_b[m]
c = load(d+"_r2_pre.mps"); c.deleteRows(ncut, np.arange(la.num_row_, lb.num_row_, dtype=np.int32)); c.changeColsBounds(la.num_col_, np.arange(la.num_col_, dtype=np.int32), lo, up); print("int changes only, no cuts", lpv(c))
