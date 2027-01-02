import sys,io,contextlib; sys.argv=['x',sys.argv[1]]
with contextlib.redirect_stdout(io.StringIO()): exec(open(sys.argv[1]+'/rp3.py').read().split("for it in range(3)")[0])
def pre(d,off):
    H=highspy.Highs(); H.setOptionValue("output_flag",False); H.setOptionValue("threads",1); H.setOptionValue("presolve_rule_off",off); H.passModel(toh(dict(d,cn=None,rn=None))); H.presolve(); return H.modelStatusToString(H.getModelStatus()),str(H.getModelPresolveStatus()).split('.')[-1],H.getPresolvedLp().num_row_
t=14; l2,u2=zero(P,sel[t]); d=dict(o,lb=l2,ub=u2); print('全部',pre(d,0))
for k in range(17): print(k,pre(d,1<<k),end=' ')
print()
# 1 列の試し固定をその下で (矛盾した列は固定、固定点まで)
import time; t0=time.time(); Q=Prop(d); B=np.where(Q.I&(Q.l==0)&(Q.u==1))[0]; print('自由な 0-1',len(B)); fx=0; bad=False
for it in range(4):
    c0=fx
    for j in B:
        if Q.l[j]==Q.u[j]: continue
        r=Q.At.indices[Q.At.indptr[j]:Q.At.indptr[j+1]]
        for v in (1,0):
            l,u=Q.l.copy(),Q.u.copy(); l[j]=u[j]=v; g=Q.run(l,u,r)
            if g is None:
                l,u=Q.l.copy(),Q.u.copy(); l[j]=u[j]=1-v; g=Q.run(l,u,r); fx+=1
                if g is None: bad=True; break
                Q.l,Q.u=g; break
        if bad or time.time()-t0>70: break
    print('周',it,'固定',fx,'矛盾' if bad else '',round(time.time()-t0,1),flush=True)
    if bad or fx==c0 or time.time()-t0>70: break
