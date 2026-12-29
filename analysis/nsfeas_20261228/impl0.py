import sys,collections,numpy as np,highspy
sys.path.insert(0,'.')
from rdmps import read
rows,obj,cols,rhs,rng,bnd,integ=read(sys.argv[1])
rl=[r for r in rows if r!=obj]; ri={r:i for i,r in enumerate(rl)}
cn=list(cols); n=len(cn); m=len(rl); K=1e4
h=highspy.Highs(); h.setOptionValue('output_flag',False)
inf=highspy.kHighsInf
lp=highspy.HighsLp(); lp.num_col_=2*n; lp.num_row_=m+n
lp.col_cost_=np.array([0.0]*n+[-1.0]*n); lp.col_lower_=np.zeros(2*n); lp.col_upper_=np.array([inf]*n+[1.0]*n)
lo=[];up=[]
for r in rl: b=rhs.get(r,0.0); lo.append(b); up.append(b)
lo+= [-inf]*n; up+=[0.0]*n
lp.row_lower_=np.array(lo); lp.row_upper_=np.array(up)
# column-wise
st=[0];idx=[];val=[]
for j,c in enumerate(cn):
    for r,v in cols[c].items():
        if r==obj: continue
        idx.append(ri[r]); val.append(v)
    idx.append(m+j); val.append(-K); st.append(len(idx))
for j in range(n):
    idx.append(m+j); val.append(1.0); st.append(len(idx))
lp.a_matrix_.format_=highspy.MatrixFormat.kColwise
lp.a_matrix_.start_=np.array(st); lp.a_matrix_.index_=np.array(idx); lp.a_matrix_.value_=np.array(val)
h.passModel(lp); h.run()
print(h.getModelStatus())
x=np.array(h.getSolution().col_value)
z=x[n:]; xx=x[:n]
zero=[cn[j] for j in range(n) if z[j]<1e-7]
print('cols',n,'implied zero',len(zero),'z<1',sum(1 for v in z if v<1-1e-7))
open(sys.argv[2],'w').write('\n'.join(zero))
