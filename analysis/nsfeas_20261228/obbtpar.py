import sys,numpy as np,highspy,math,time,gzip
sys.path.insert(0,'.')
from rdmps import read
rows,obj,cols,rhs,rng,bnd,integ=read(sys.argv[1])
rl=[r for r in rows if r!=obj]; ri={r:i for i,r in enumerate(rl)}; cn=list(cols); n=len(cn); m=len(rl)
h=highspy.Highs(); h.setOptionValue('output_flag',False)
lp=highspy.HighsLp(); lp.num_col_=n; lp.num_row_=m
lp.col_cost_=np.zeros(n); lp.col_lower_=np.zeros(n); lp.col_upper_=np.full(n,highspy.kHighsInf)
b=np.array([rhs.get(r,0.0) for r in rl]); lp.row_lower_=b; lp.row_upper_=b
st=[0];idx=[];val=[]
for c in cn:
    for r,v in cols[c].items():
        if r!=obj: idx.append(ri[r]); val.append(v)
    st.append(len(idx))
lp.a_matrix_.format_=highspy.MatrixFormat.kColwise; lp.a_matrix_.start_=np.array(st); lp.a_matrix_.index_=np.array(idx); lp.a_matrix_.value_=np.array(val)
h.passModel(lp); h.run(); t=time.time(); ub=[]
K,P=int(sys.argv[3]),int(sys.argv[4])
J=list(range(K,n,P))
for j in J:
    h.changeColCost(j,-1.0); h.run(); v=-h.getInfo().objective_function_value; h.changeColCost(j,0.0)
    ub.append(math.floor(v+1e-7))
    if len(ub)%500==0: print(j,round(time.time()-t,1),flush=True)
open(sys.argv[2],'w').write('\n'.join(f'{cn[j]} {u}' for j,u in zip(J,ub)))
print('done',round(time.time()-t,1))
