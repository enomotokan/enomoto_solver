import highspy, numpy as np, collections, sys, time
p=sys.argv[1]; t0=time.time()
h=highspy.Highs(); h.setOptionValue('output_flag',False)
h.readModel(f'.miplib_cache/{p}.mps'); lp=h.getLp(); print('read',time.time()-t0,flush=True)
names=list(lp.col_names_); it=np.array([int(v) for v in lp.integrality_]); lo=np.array(lp.col_lower_); up=np.array(lp.col_upper_)
print('copied',time.time()-t0,flush=True)
h.presolve(); print('presolved',time.time()-t0,flush=True)
q=h.getPresolvedLp(); qn=list(q.col_names_); print('names',len(qn),qn[:3],time.time()-t0,flush=True)
keep=set(qn); idx={n:i for i,n in enumerate(names)}
rem=[i for i,n in enumerate(names) if n not in keep]
print(' removed',len(rem),dict(collections.Counter(('int' if it[i] else 'cont') for i in rem)),flush=True)
ql=np.array(q.col_lower_); qu=np.array(q.col_upper_); qi=np.array([int(v) for v in q.integrality_])
t=sum(1 for k,n in enumerate(qn) if n in idx and (ql[k]>lo[idx[n]]+1e-9 or qu[k]<up[idx[n]]-1e-9))
print(' kept with tightened bounds',t,'kept int',int((qi!=0).sum()),'kept cont',int((qi==0).sum()),flush=True)
print(' rows',lp.num_row_,'->',q.num_row_,'nnz',len(lp.a_matrix_.value_),'->',len(q.a_matrix_.value_),flush=True)
# 消えた列のうち、元の境界で固定のもの・目的係数 0 のもの
c=np.array(lp.col_cost_)
remc=[i for i in rem if it[i]==0]; remi=[i for i in rem if it[i]!=0]
print(' removed cont',len(remc),'removed int',len(remi),'removed cont with zero cost',sum(1 for i in remc if c[i]==0))
print(' integrality codes orig',collections.Counter(it.tolist()),'presolved',collections.Counter(qi.tolist()))
