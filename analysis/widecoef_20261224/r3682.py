import sys; sys.path.insert(0,'/home/user/enomoto_solver/analysis/widecoef_20261224')
import highspy,numpy as np
from fractions import Fraction as F
S='/tmp/claude-0/s/791432708103/scratchpad/'
h=highspy.Highs(); h.setOptionValue('output_flag',False); h.readModel(S+'r3682.mps')
for pre in('on','off'):
    h.setOptionValue('presolve',pre); h.clearSolver(); h.run(); i=h.getInfo(); print('HiGHS',pre,h.getModelStatus(),i.objective_function_value,'viol',i.max_primal_infeasibility)
lp=h.getLp(); n=lp.num_col_; m=lp.num_row_
A=[[F(0)]*n for _ in range(m)]
a=lp.a_matrix_; M=np.zeros((m,n)); col=a.format_==highspy.MatrixFormat.kColwise
for k in range(n if col else m):
    for t in range(a.start_[k],a.start_[k+1]):
        if col: M[a.index_[t]][k]=a.value_[t]
        else: M[k][a.index_[t]]=a.value_[t]
lo,up=np.array(lp.col_lower_),np.array(lp.col_upper_); L,U=np.array(lp.row_lower_),np.array(lp.row_upper_)
fr=[j for j in range(n) if lo[j]<up[j]]; print('free',fr)
# 等式 4 本を自由な列で厳密に掃き出す
R=[[F(M[i][j]) for j in fr]+[F(L[i])-sum(F(M[i][j])*F(lo[j]) for j in range(n) if j not in fr)] for i in range(4)]
piv=[]; r=0
for c in range(len(fr)):
    k=max(range(r,4),key=lambda i:abs(R[i][c]),default=None)
    if r==4 or R[k][c]==0: continue
    R[r],R[k]=R[k],R[r]; print('列',fr[c],'軸',float(R[r][c]),'同じ段の最大',max(abs(float(v)) for v in R[r][:-1])); 
    p=R[r][c]; R[r]=[v/p for v in R[r]]
    for i in range(4):
        if i!=r and R[i][c]!=0:
            q=R[i][c]; R[i]=[x-q*y for x,y in zip(R[i],R[r])]
    piv.append(fr[c]); r+=1
for q,row in zip(piv,R): print('x%d ='%q,float(row[-1]),{fr[c]:-float(v) for c,v in enumerate(row[:-1]) if v!=0 and fr[c]!=q},'境界',lo[q],up[q])

# 等式を緩める量 d (各行 ±d) の最小を、厳密な有理数で LP として解く代わりに HiGHS の弾性の LP で見て、最後の点を厳密に評価
import itertools
def elastic(scale):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('primal_feasibility_tolerance',1e-10); h.setOptionValue('dual_feasibility_tolerance',1e-10)
    # 中心 (整数・境界の中点) からのずれで書き、右辺の桁を落とす
    c0=[F(lo[j]) for j in range(n)]
    for j in range(n): h.addVar(0.0,float(F(up[j])-c0[j]))
    h.addVar(0.0,1e30); h.changeColCost(n,1.0)
    for i in range(m):
        act=sum(F(M[i][j])*c0[j] for j in range(n)); s_=scale
        nz=[j for j in range(n) if M[i][j]!=0]
        if U[i]<1e30: h.addRow(-1e30,float(F(U[i])-act),len(nz)+1,np.array(nz+[n]),np.array([M[i][j] for j in nz]+[-1.0]))
        if L[i]>-1e30: h.addRow(float(F(L[i])-act),1e30,len(nz)+1,np.array(nz+[n]),np.array([M[i][j] for j in nz]+[1.0]))
    h.run(); x=h.getSolution().col_value; X=[c0[j]+F(x[j]) for j in range(n)]
    v=[(float(max(sum(F(M[i][j])*X[j] for j in range(n))-F(U[i]) if U[i]<1e30 else F(0), F(L[i])-sum(F(M[i][j])*X[j] for j in range(n)) if L[i]>-1e30 else F(0))),i) for i in range(m)]
    print('弾性',h.getModelStatus(),'最小の最大の破れ',x[n],'厳密に測ると',sorted(v)[-5:]); return X
elastic(1)
