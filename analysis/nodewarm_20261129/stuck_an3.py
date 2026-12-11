import numpy as np, scipy.sparse as sp, pickle
m,nt,r,b,lb,ub,c,basis,nb,A=pickle.load(open('stuck.pkl','rb')); no=nt-m
sl=np.arange(no,nt); eqr=np.where(lb[sl]==ub[sl])[0]
print("eq rows range",eqr.min(),eqr.max(),"contiguous",np.all(np.diff(eqr)==1))
print("basis[207] col",basis[207],"slack of row",basis[207]-no if basis[207]>=no else None, "lb ub",lb[basis[207]],ub[basis[207]])
eqsl=no+eqr; inb=np.isin(eqsl,basis); print("eq-row slacks basic:",inb.sum(),[int(eqr[i]) for i in np.where(inb)[0]][:10])
# dependency vector among equality rows: left null of E (structural part)
E=A[eqr,:no].tocsr(); cols=np.unique(E.indices); Ed=E[:,cols].toarray()
U,S,Vt=np.linalg.svd(Ed); y=U[:,-1]; print("dep combo: #nonzero(|y|>1e-6)",(np.abs(y)>1e-6).sum(),"y*b(rhs) =",float(y@b[eqr]),"(0 -> consistent)")
big=np.argsort(-np.abs(y))[:8]; print("dep weights",[(int(eqr[i]),round(float(y[i]),4)) for i in big])
# structure of eq rows
for i in [0,1,100,207,299]:
    row=E[np.where(eqr==i)[0][0]]; print("row",i,"nnz",row.nnz,"vals",np.unique(row.data)[:5],"rhs",b[i])
