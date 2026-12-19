import highspy, sys, numpy as np
d = sys.argv[1]
def load(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.readModel(f); return h
b = load(d+"_r2_pre.mps"); lb = b.getLp()
a = load(d+"_r1_post.mps"); n0 = a.getLp().num_row_
isint = np.array([int(t) for t in lb.integrality_])
A = lb.a_matrix_; 
# row-wise
st, idx, val = np.array(A.start_), np.array(A.index_), np.array(A.value_)
# column-wise -> rows
rows = {}
for j in range(lb.num_col_):
    for k in range(st[j], st[j+1]):
        i = idx[k]
        if i >= n0: rows.setdefault(i, []).append((j, val[k]))
base = None
a.setOptionValue("solve_relaxation", True); a.run(); base = a.getInfo().objective_function_value
print("base", base)
for i in sorted(rows):
    r = rows[i]; ni = sum(isint[j] for j, _ in r)
    cont_unb = sum(1 for j,_ in r if isint[j]==0)
    c = load(d+"_r1_post.mps")
    cols = np.array([j for j,_ in r], dtype=np.int32); vals = np.array([v for _,v in r])
    c.addRow(lb.row_lower_[i], lb.row_upper_[i], len(cols), cols, vals)
    c.setOptionValue("solve_relaxation", True); c.run()
    print(i, "nnz", len(r), "int", ni, "cont", cont_unb, "lo", lb.row_lower_[i], "up", lb.row_upper_[i], "coef range", min(abs(v) for _,v in r), max(abs(v) for _,v in r), "LP+", c.getInfo().objective_function_value - base)
