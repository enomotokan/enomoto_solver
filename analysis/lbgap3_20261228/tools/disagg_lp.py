import highspy, sys, collections, numpy as np
h=highspy.Highs(); h.setOptionValue('output_flag',False); h.readModel(sys.argv[1]); lp=h.getLp(); A=lp.a_matrix_
isb=[t==highspy.HighsVarType.kInteger for t in lp.integrality_]; n=lp.num_col_
R=collections.defaultdict(list)
for j in range(n):
    for k in range(A.start_[j],A.start_[j+1]): R[A.index_[k]].append((j,A.value_[k]))
def lpval(hh):
    hh.setOptionValue('solve_relaxation',True); hh.run(); return hh.getInfo().objective_function_value
print('LP', lpval(h))
add=[]
for i,es in R.items():
    bs=[(j,a) for j,a in es if isb[j]]
    if len(bs)!=1: continue
    xb,ab=bs[0]; cs=[(j,a) for j,a in es if not isb[j]]
    # row: sum a_j y_j + ab x <= ru  (ru=0) with a_j>0, ab<0, y>=0
    if lp.row_upper_[i]==0 and ab<0 and all(a>0 and lp.col_lower_[j]==0 for j,a in cs):
        U=-ab
        for j,a in cs: add.append((j,xb,min(lp.col_upper_[j],U/a)))
    if lp.row_lower_[i]==0 and ab>0 and all(a<0 and lp.col_lower_[j]==0 for j,a in cs):
        U=ab
        for j,a in cs: add.append((j,xb,min(lp.col_upper_[j],U/-a)))
print('disagg rows', len(add))
for j,xb,u in add: h.addRow(-highspy.kHighsInf,0,2,np.array([j,xb],dtype=np.int32),np.array([1.0,-u]))
print('LP+disagg', lpval(h))
