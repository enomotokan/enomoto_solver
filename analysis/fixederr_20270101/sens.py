# 根の LP (MPS) の行を 1 本ずつ 1e-9 緩めた・きつくしたときの厳密な最適値の動き: sens.py mps [幅]
import sys; sys.path.insert(0,"/home/user/enomoto_solver/analysis/widecoef_20261224"); import highspy, exact
h=highspy.Highs(); h.setOptionValue("output_flag",False); h.readModel(sys.argv[1]); L=h.getLp(); e=float(sys.argv[2]) if len(sys.argv)>2 else 1e-9
A=L.a_matrix_; R=[[] for _ in range(L.num_row_)]
for j in range(L.num_col_):
    for k in range(A.start_[j],A.start_[j+1]): R[A.index_[k]].append((j,A.value_[k]))
def val(rows):
    r=exact.check((list(L.col_lower_),list(L.col_upper_),None,list(L.col_cost_),rows),"off",1e-9); return r if isinstance(r,str) or r is None else r[0]
B=[(sorted(r),l,u) for r,l,u in zip(R,L.row_lower_,L.row_upper_)]; z=val(B); print("元",z)
for i in range(len(B)):
    o=[]
    for s in (-e,e):
        C=list(B); r,l,u=C[i]; C[i]=(r,l+s,u+s); v=val(C); o.append(v if isinstance(v,(str,type(None))) else round(v-z,4))
    if any(isinstance(v,(str,type(None))) or abs(v)>1e-4 for v in o): print("行",i,"-e / +e:",o)
