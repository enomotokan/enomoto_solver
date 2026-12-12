# HiGHS の前処理で消えた列を、乱した目的の LP 緩和を前処理後で解いて postsolve し、値が一定 (固定) か動く (置き換え) かで分ける
import highspy, numpy as np, sys, collections, time
p=sys.argv[1]; off=int(sys.argv[2]) if len(sys.argv)>2 else 0; K=3
h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1)
if off: h.setOptionValue('presolve_rule_off',off)
h.readModel(f'.miplib_cache/{p}.mps'); lp=h.getLp()
names=list(lp.col_names_); it=np.array([int(v) for v in lp.integrality_])
t=time.time(); h.presolve(); q=h.getPresolvedLp(); print('presolve',round(time.time()-t,1),'cols',lp.num_col_,'->',q.num_col_,flush=True)
keep=set(q.col_names_); rem=[i for i,n in enumerate(names) if n not in keep]
vals=[]
rng=np.random.default_rng(1)
for k in range(K):
    g=highspy.Highs(); g.setOptionValue('output_flag',False); g.setOptionValue('threads',1); g.setOptionValue('presolve','off')
    qq=h.getPresolvedLp()
    qq.integrality_=[highspy.HighsVarType.kContinuous]*qq.num_col_
    if k>0: qq.col_cost_=list(rng.normal(size=qq.num_col_))
    g.passModel(qq); g.run(); s=g.getSolution()
    if g.getModelStatus()!=highspy.HighsModelStatus.kOptimal: print('lp status',g.getModelStatus()); 
    hs=highspy.HighsSolution(); hs.col_value=list(s.col_value); hs.row_value=list(s.row_value); hs.value_valid=True
    hs.col_dual=list(s.col_dual); hs.row_dual=list(s.row_dual); hs.dual_valid=True
    h.postsolve(hs); v=np.array(h.getSolution().col_value); vals.append(v); print('lp',k,round(time.time()-t,1),flush=True)
V=np.array(vals)[:,rem]; const=np.ptp(V,axis=0)<1e-7
c=collections.Counter((('int' if it[i] else 'cont'),('const' if cst else 'moves')) for i,cst in zip(rem,const))
print(p,'off',off,'removed',len(rem),dict(c))
# 一定の整数列の値の分け
iv=collections.Counter(round(float(V[0,j])) for j,i in enumerate(rem) if it[i] and const[j]); print(' const int values',dict(iv))
