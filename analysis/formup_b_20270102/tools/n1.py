import sys; sys.path.insert(0,'.')
from lib import *
import gzip,time
def sol(p,m):
    d={nm:j for j,nm in enumerate(m['cn'])}; x=np.zeros(len(m['c']))
    for l in gzip.open(f'../sol/{p}.1.sol.gz','rt'):
        t=l.split()
        if len(t)>=2 and t[0] in d: x[d[t[0]]]=float(t[1])
    return x
p='neos-5195221-niemur'; m=read(f'../mps/{p}.mps.gz'); A=m['A'].tocsr(); n=len(m['c']); nr=A.shape[0]; x=sol(p,m); mode=sys.argv[1]
R=[(A.indices[A.indptr[i]:A.indptr[i+1]],A.data[A.indptr[i]:A.indptr[i+1]]) for i in range(nr)]
par=list(range(n))
def f(a):
    while par[a]!=a: par[a]=par[par[a]]; a=par[a]
    return a
for i,(j,v) in enumerate(R):
    if len(j)==2 and m['rl'][i]==m['ru'][i]==0 and v[0]==-v[1]: a,b=sorted((f(j[0]),f(j[1]))); par[b]=a
rep=np.array([f(a) for a in range(n)])
gub={}
for i,(j,v) in enumerate(R):
    if m['rl'][i]==m['ru'][i]==1 and (v==1).all() and m['I'][j].all():
        for z in j: gub.setdefault(int(z),j)
I=m['I']; low={}; up={}; vb={}
for i,(j,v) in enumerate(R):
    c=~I[j]
    if c.sum()!=1: continue
    q=int(j[c][0]); o=j[~c]; w=v[~c]
    if v[c][0]!=1: continue
    if m['rl'][i]==-1 and m['ru'][i]==INF and (w==-1).sum()==1: low[q]=(i,int(o[w==-1][0]),dict(zip(map(int,o[w!=-1]),-w[w!=-1])))
    elif m['ru'][i]==0 and len(o)==1 and w[0]==-1: vb[q]=(i,int(o[0]))
    elif m['ru'][i]==0: up[q]=(i,dict(zip(map(int,o),-w)))
print('low',len(low),'up',len(up),'vb',len(vb)); P=[]
for q,(i,xx,L) in low.items():
    if q in up and q in vb and up[q][1]==L and vb[q][1]==xx:
        S=gub.get(next(iter(L)));
        if S is not None and all(k in set(S.tolist()) for k in L): P.append((q,xx,S.tolist(),[L.get(int(k),0.) for k in S],i,up[q][0],vb[q][0]))
print('積',len(P),'例',P[0][:4]); print('a_min=0 の数',sum(min(a)<=0 for *_,a,_,_,_ in [(1,t[3],0,0,0) for t in P]))
rows=[];lo=[];hi=[];drop=set();newc=[];xn=list(x)
def add(d,l,u): rows.append(d); lo.append(l); hi.append(u)
Lk=collections.defaultdict(dict)
for q,xx,S,a,i,u,b in P:
    if 't' in mode:   # しきい値の行 q >= t x - Σ (t-a_k)^+ z_k
        for t in sorted(set(a)): add({q:1.,xx:-t,**{z:t-s for z,s in zip(S,a) if s<t}},0.,INF)
    if 'w' in mode:
        W=[n+len(newc)+k for k in range(len(S))]; newc+=S; xn+=[x[xx]*x[z] for z in S]
        add({q:-1.,**{w:s for w,s in zip(W,a) if s}},0.,0.); add({xx:-1.,**{w:1. for w in W}},0.,0.); drop|={i,u,b}
        Lk[rep[xx],tuple(S)]=W
        for w,z in zip(W,S): add({w:1.,z:-1.},-INF,0.)
if 'c' in mode:
    for i,(j,v) in enumerate(R):
        if m['ru'][i]==1 and m['rl'][i]==-INF and (v==1).all() and len(j)==2:
            G={k[1] for k in Lk if 0} 
    byx=collections.defaultdict(dict)
    for (xx,S),W in Lk.items(): byx[xx][S]=W
    nc=0
    for i,(j,v) in enumerate(R):
        if m['ru'][i]==1 and m['rl'][i]==-INF and (v==1).all() and len(j)==2:
            a,b=rep[j]
            for S in set(byx[a])&set(byx[b]):
                nc+=1
                for k,z in enumerate(S): add({byx[a][S][k]:1.,byx[b][S][k]:1.,z:-1.},-INF,0.)
    print('クリーク×z',nc)
keep=[i for i in range(nr) if i not in drop]; N=n+len(newc); ri=[];ci=[];va=[]
for k,i in enumerate(keep): ri+=[k]*len(R[i][0]); ci+=list(R[i][0]); va+=list(R[i][1])
for k,dd in enumerate(rows):
    for a,b in dd.items(): ri.append(len(keep)+k); ci.append(a); va.append(b)
M=len(keep)+len(rows); z=np.zeros(len(newc))
q=dict(A=sp.csc_matrix((va,(ri,ci)),shape=(M,N)),c=np.r_[m['c'],z],lb=np.r_[m['lb'],z],ub=np.r_[m['ub'],z+1],I=np.r_[I,z>1],rl=np.r_[m['rl'][keep],lo],ru=np.r_[m['ru'][keep],hi],cn=m['cn']+[f'W{k}' for k in range(len(newc))],rn=[f'R{i}' for i in range(M)],off=m['off'],sense=m['sense'])
ax=q['A']@np.array(xn); print(mode,stat(q),'違反',max((q['rl']-ax).max(),(ax-q['ru']).max()))
t=time.time(); r=lp(q,tl=100); print('LP',r[:2],round(time.time()-t,1),'最適',m['c']@x); print('前処理後',stat(hpre(q))); write(q,f'{p}.{mode}.mps')
