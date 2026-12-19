import numpy as np, scipy.sparse as sp, scipy.sparse.linalg as sla, pickle, time, collections
m,nt,r,b,lb,ub,c,basis,nb,A=pickle.load(open('stuck.pkl','rb')); no=nt-m
# 1. equality rows rank (structural part)
sl=np.arange(no,nt); eqr=np.where(lb[sl]==ub[sl])[0]
E=A[eqr,:no].tocsr(); cols=np.unique(E.indices); Ed=E[:,cols].toarray()
print("eq rows",len(eqr),"touch cols",len(cols),"rank",np.linalg.matrix_rank(Ed), "sv min",np.linalg.svd(Ed,compute_uv=False)[-5:])
# 2. basis
B=A[:,basis].tocsc()
t0=time.time()
lu=sla.splu(B,permc_spec='COLAMD',diag_pivot_thresh=1.0)
print("splu ok",time.time()-t0,"nnz L+U",lu.L.nnz+lu.U.nnz)
d=np.abs(lu.U.diagonal()); print("U diag min/max",d.min(),d.max(), "count <1e-8",(d<1e-8).sum(),"<1e-6",(d<1e-6).sum())
# inverse iteration smallest singular: v s.t. Bv small
rng=np.random.default_rng(0); v=rng.standard_normal(m); v/=np.linalg.norm(v)
for k in range(30):
    w=lu.solve(lu.solve(v,trans='T'))  # (B^T B)^-1 v
    v=w/np.linalg.norm(w)
s=np.linalg.norm(B@v); print("smallest sigma est (right)",s)
u=rng.standard_normal(m); u/=np.linalg.norm(u)
for k in range(30):
    w=lu.solve(lu.solve(u),trans='T'); u=w/np.linalg.norm(w)
print("smallest sigma est (left)",np.linalg.norm(B.T@u))
pickle.dump((v,u),open('null.pkl','wb'))
iv=np.argsort(-np.abs(v))[:40]; iu=np.argsort(-np.abs(u))[:40]
print("right vec: big entries (pos,col,val):",[(int(i),int(basis[i]),round(float(v[i]),4)) for i in iv[:20]])
print("  #|v|>1e-3:",(np.abs(v)>1e-3).sum(),"of which slacks",(basis[np.abs(v)>1e-3]>=no).sum())
print("left vec rows (row,val):",[(int(i),round(float(u[i]),4)) for i in iu[:20]])
print("  #|u|>1e-3:",(np.abs(u)>1e-3).sum(),"eq rows among",np.isin(np.where(np.abs(u)>1e-3)[0],eqr).sum(), "row207 u",u[207])
# rho row 207 norm: e_207^T B^-1
e=np.zeros(m); e[207]=1; rho=lu.solve(e,trans='T'); print("||rho_207||",np.linalg.norm(rho),"cond est (1/sigma)",1/s)
