# 厳密な内部を持てない列・行 (必ず境界) を LP で求める: max Σ min(s_i, eps)
import highspy,numpy as np,sys,scipy.sparse as sp,time
D=__import__('os').environ['CLS_DIR']+'/'; eps=float(sys.argv[1])
h=highspy.Highs(); h.silent(); h.readModel(D+'irish0.mps'); lp=h.getLp(); n,m=lp.num_col_,lp.num_row_
A=lp.a_matrix_; M=sp.csc_matrix((np.array(A.value_),np.array(A.index_),np.array(A.start_)),shape=(m,n))
l,u=np.array(lp.col_lower_),np.array(lp.col_upper_); rl,ru=np.array(lp.row_lower_),np.array(lp.row_upper_)
sc=np.maximum(1,np.asarray(abs(M).max(axis=1).todense()).ravel())
ineq=rl<ru; I=np.flatnonzero(ineq)
# 行の活動量の列 a = Mx
G=sp.vstack([sp.hstack([M,-sp.identity(m)])]).tocsr(); N=n+m
L=np.r_[l,rl]; U=np.r_[u,ru]; w=np.r_[np.ones(n),sc]
f=np.flatnonzero(L<U); lo=f[np.isfinite(L[f])]; up=f[np.isfinite(U[f])]
k1,k2=len(lo),len(up)
T1=sp.hstack([sp.csr_matrix((np.ones(k1),(np.arange(k1),lo)),shape=(k1,N)),-sp.diags(w[lo]),sp.csr_matrix((k1,k2))])
T2=sp.hstack([sp.csr_matrix((np.ones(k2),(np.arange(k2),up)),shape=(k2,N)),sp.csr_matrix((k2,k1)),sp.diags(w[up])])
Z=sp.vstack([sp.hstack([G,sp.csr_matrix((m,k1+k2))]),T1,T2]).tocsc()
p=highspy.HighsLp(); p.num_col_=N+k1+k2; p.num_row_=m+k1+k2
p.col_cost_=np.r_[np.zeros(N),-np.ones(k1+k2)]; p.col_lower_=np.r_[L,np.zeros(k1+k2)]; p.col_upper_=np.r_[U,np.full(k1+k2,eps)]
p.row_lower_=np.r_[np.zeros(m),L[lo],np.full(k2,-np.inf)]; p.row_upper_=np.r_[np.zeros(m),np.full(k1,np.inf),U[up]]
p.a_matrix_.format_=highspy.MatrixFormat.kColwise; p.a_matrix_.start_=Z.indptr; p.a_matrix_.index_=Z.indices; p.a_matrix_.value_=Z.data
k=highspy.Highs(); k.silent(); k.passModel(p); k.setOptionValue('solver','ipm'); k.setOptionValue('run_crossover','off'); k.setOptionValue('threads',1); t=time.time(); k.run()
s=np.array(k.getSolution().col_value)[N:]/eps
print(k.modelStatusToString(k.getModelStatus()),f'{time.time()-t:.0f}s','Σ/eps',s.sum(),'of',k1+k2,'hist',np.histogram(s,[-1,1e-6,1e-4,1e-2,.1,.5,.99,2])[0])
z=np.zeros((2,N),bool); z[0,lo[s[:k1]<1e-2]]=1; z[1,up[s[k1:]<1e-2]]=1
print('cols lo/up',z[0,:n].sum(),z[1,:n].sum(),'rows lo/up',z[0,n:].sum(),z[1,n:].sum(),'ints',(z[:, :n].any(0)&(np.array([t==highspy.HighsVarType.kInteger for t in lp.integrality_]))).sum()); np.save(D+f'sup_{eps:g}.npy',z)
