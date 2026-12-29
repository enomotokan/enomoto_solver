import sys,numpy as np,highspy,random,math,time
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
h.passModel(lp); h.run()
random.seed(1); S=random.sample(range(n),int(sys.argv[2])); t=time.time()
tight=0; ratios=[]
for j in S:
    c=np.zeros(n); c[j]=-1; h.changeColsCost(n, np.arange(n,dtype=np.int32), c); h.run()
    lpmax=-h.getInfo().objective_function_value
    rowub=min(rhs.get(r,0)/v for r,v in cols[cn[j]].items() if r!=obj)
    fl=math.floor(lpmax+1e-9); fr=math.floor(rowub+1e-9)
    if fl<fr: tight+=1
    ratios.append((fl+1)/(fr+1))
print('sample',len(S),'tightened',tight,'mean (lp+1)/(row+1)',sum(ratios)/len(ratios),'secs',round(time.time()-t,1))
print('zero ub',sum(1 for r in ratios if r<1 and False))
