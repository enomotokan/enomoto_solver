"""kakapo: 順序の 0-1 の対。最長路で決まる対を固定 (変わらなくなるまで)、残りは y' = 1 - y にまとめ、2 本の行を 1 本の範囲の行に"""
from lib import *; import pickle
m,g=pickle.load(open('neos-5107597-kakapo.pkl','rb')); q=g; A=q['A'].tocsr(); B=q['I']; P=collections.defaultdict(list); pre=[]; keep=np.ones(A.shape[0],bool)
for i in range(A.shape[0]):
    J=A.indices[A.indptr[i]:A.indptr[i+1]]; V=A.data[A.indptr[i]:A.indptr[i+1]]; b=[k for k in range(len(J)) if B[J[k]]]; c=[k for k in range(len(J)) if not B[J[k]]]
    if len(c)!=2 or V[c[0]]!=-V[c[1]]: continue
    a,d=sorted((int(J[k]),V[k]) for k in c); s=a[1]; rl,ru=q['rl'][i],q['ru'][i]
    f=lambda w: (((rl-w)/s,(ru-w)/s) if s>0 else ((ru-w)/s,(rl-w)/s))
    if b: P[a[0],d[0]].append((int(J[b[0]]),f(0),f(V[b[0]]),i))
    else: pre.append((a[0],d[0],*f(0)))
N=sorted({j for k in P for j in k}|{j for a,d,_,_ in pre for j in (a,d)}); ix={j:k for k,j in enumerate(N)}; n=len(N); M=np.full((n,n),-INF)
def add(a,d,lo,hi): M[ix[d],ix[a]]=max(M[ix[d],ix[a]],lo); M[ix[a],ix[d]]=max(M[ix[a],ix[d]],-hi)
for p in pre: add(*p)
fixed={}
for r in range(20):
    for k in range(n): M=np.maximum(M,M[:,k:k+1]+M[k:k+1,:])
    new=0
    for (a,d),T in P.items():
        if (a,d) in fixed: continue
        lo,hi=M[ix[d],ix[a]],-M[ix[a],ix[d]]; al=[[v for v,(l,h) in ((0,t[1]),(1,t[2])) if max(l,lo)<=min(h,hi)+1e-9 and abs(l)<7000] or [v for v,(l,h) in ((0,t[1]),(1,t[2])) if max(l,lo)<=min(h,hi)+1e-9] for t in T]
        al=[[v for v,(l,h) in ((0,t[1]),(1,t[2])) if max(l,lo)<=min(h,hi)+1e-9] for t in T]
        ok=[(v,w) for v in al[0] for w in al[1] if max(T[0][1+v][0],T[1][1+w][0],lo)<=min(T[0][1+v][1],T[1][1+w][1],hi)+1e-9]
        if len(ok)==1:
            fixed[a,d]=ok[0]; new+=1
            for t,v in zip(T,ok[0]): add(a,d,*t[1+v])
    print('巡',r,'固定した対',len(fixed),flush=True)
    if not new: break
rest=[k for k in P if k not in fixed]; print('残る対',len(rest),'COPT の 0-1',1443)
# 仮定の伝播: 対を片方に置いて最長路に正の閉路が出れば固定
nf=0
for a,d in rest:
    T=P[a,d]
    for v in (0,1):
        w=1-v; lo=max(T[0][1+v][0],T[1][1+w][0]); hi=min(T[0][1+v][1],T[1][1+w][1])
        # xa-xd>=lo : d->a; 閉路 M[a->d]+lo>0
        if M[ix[a],ix[d]]+lo>1e-6 or M[ix[d],ix[a]]-hi>1e-6: nf+=1
print('1 本の仮定で固定',nf)
print('順序の行',len(pre),'残りの連続',(~q['I']).sum())
# 行列を作る
h=dict(q); lb=q['lb'].copy();ub=q['ub'].copy(); C=q['A'].tolil(); rl=q['rl'].copy(); ru=q['ru'].copy(); dead=[]
for (a,d),ok in fixed.items():
    for t,v in zip(P[a,d],ok): lb[t[0]]=ub[t[0]]=v
for k in rest:
    t,u=P[k]; i,j=t[3],u[3]; w=C[j,u[0]]; C[j,u[0]]=0; C[j,t[0]]=-w; rl[j]-=w; ru[j]-=w
h.update(A=C.tocsc(),lb=lb,ub=ub,rl=rl,ru=ru); k=hpre(h); print('HiGHS の後',stat(k),'LP',lp(k)[:2]); kinds(k,6); pickle.dump(k,open('kakapo_p.pkl','wb')); write(k,'kakapo_p.mps')
