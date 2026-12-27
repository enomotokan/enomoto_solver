# eq.py 種 固定列? 等式行? : 種 0 は入れ替えなし
import highspy,numpy as np,sys,scipy.sparse as sp
D=__import__('os').environ['CLS_DIR']+'/'; sd,fc,fr=map(int,sys.argv[1:4])
h=highspy.Highs(); h.silent(); h.readModel(D+'irish0.mps'); lp=h.getLp(); n,m=lp.num_col_,lp.num_row_
A=lp.a_matrix_; M=sp.csc_matrix((np.array(A.value_),np.array(A.index_),np.array(A.start_)),shape=(m,n))
l,u=np.array(lp.col_lower_),np.array(lp.col_upper_); rl,ru=np.array(lp.row_lower_),np.array(lp.row_upper_)
z=np.load(D+'sup_0.001.npy')
if fc: c=(u-l>0)&(u-l<1e-6); mid=np.round((l+u)/2,7); mid=np.clip(mid,l,u); l=np.where(c,mid,l); u=np.where(c,mid,u)
if fr: r=z[1,n:]; rl=np.where(r,ru,rl); 
np.savetxt(D+f'eqb_{fc}{fr}.txt',np.r_[np.c_[l,u],np.c_[rl,ru]],fmt='%.17g')
if sd: g=np.random.default_rng(sd); p=g.permutation(n); q=g.permutation(m)
else: p=np.arange(n); q=np.arange(m)
M=M[:,p][q,:].tocsc(); M.sort_indices()
k=highspy.HighsLp(); k.num_col_,k.num_row_=n,m; k.col_cost_=np.zeros(n); k.col_lower_=l[p]; k.col_upper_=u[p]; k.row_lower_=rl[q]; k.row_upper_=ru[q]
k.a_matrix_.format_=highspy.MatrixFormat.kColwise; k.a_matrix_.start_=M.indptr; k.a_matrix_.index_=M.indices; k.a_matrix_.value_=M.data
H=highspy.Highs(); H.silent(); H.passModel(k)
for a,b in dict(presolve="off",solver="ipx",ipm_iteration_limit=200,run_crossover="off",run_centring=True,threads=1).items(): H.setOptionValue(a,b)
H.run(); x=np.empty(n); x[p]=np.array(H.getSolution().col_value); np.savetxt(D+f'eq{fc}{fr}_{sd}.txt',x,fmt='%.17g')
print(fc,fr,sd,'rows eq',int((rl==ru).sum()),'iters',H.getInfo().ipm_iteration_count,flush=True)
