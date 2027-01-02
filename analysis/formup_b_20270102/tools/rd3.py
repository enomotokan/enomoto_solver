"""rd-rplusc-21: 3 つの選びの大 M を束ねた行  x1 + a·c >= Σ_{k∈S} z_k m_k(a)、m_k(a) = min_{t∋k} min{x1 + a·c : 箱, t の接線}。S は 3 つの選びの組それぞれ、a は接線の向き。
LP は元の接線を抜いて解く (元の LP では接線は全部ゆるい。抜いた LP の値も正しい下界)。引数 回数 [fam]: fam なら 2 列の族の写しも入れる"""
import sys; from lib import *; import fam,rowblk as rb,time,pickle
p='rd-rplusc-21'; N=int(sys.argv[1]); m=read(f'../mps/{p}.mps.gz'); _,xs=rb.best(p,m); A=m['A'].tocsr(); ip,ix,va=A.indptr,A.indices,A.data; cn=m['cn']; x1=0; n=len(cn); T=collections.defaultdict(list); dr=[]
for i in np.flatnonzero(np.diff(ip)>=5):
    j=ix[ip[i]:ip[i+1]]; v=va[ip[i]:ip[i+1]]; b=abs(v)>=9e6
    if b.sum()==3 and x1 in j: dr.append(i); T[tuple(sorted(j[b].tolist()))].append((dict(zip(j[~b].tolist(),v[~b].tolist())),m['rl'][i]+3e7))
Y=sorted({c for t in T.values() for d,_ in t for c in d}-{x1}); ts=list(T); W=np.array([[[T[t][r][0].get(c,0.) for c in Y] for r in range(5)] for t in ts]); R=np.array([[T[t][r][1] for r in range(5)] for t in ts]); _,parts=pickle.load(open('rd2.pkl','rb')); gid=[{z:k for k,z in enumerate(g)} for g in parts]; idx=[np.array([next(g[z] for z in t if z in g) for t in ts]) for g in gid]
lo,hi=m['lb'][Y],m['ub'][Y]
def mk(a):
    """各 t の min_{c in 箱} max_r (R - W c) + a c を、双対の上からの近似でなく下からの安全な値で: 1 本の接線の重み付き平均 (単体の上の λ) の箱の最小の最大。λ は各接線と 2 本の組の 11 等分だけ見る"""
    best=np.full(len(ts),-np.inf)
    L=[np.eye(5)[r] for r in range(5)]+[np.eye(5)[r]*u/8+np.eye(5)[s]*(1-u/8) for r in range(5) for s in range(r) for u in range(1,8)]
    for l in L:
        w=a-np.tensordot(l,W,(0,1)); best=np.maximum(best,R@l+np.where(w>0,w*lo,w*hi).sum(1))
    return best
keep=np.setdiff1d(np.arange(A.shape[0]),dr); q=dict(m); q['A']=A[keep].tocsc(); q['rl']=m['rl'][keep]; q['ru']=m['ru'][keep]; q['rn']=[m['rn'][i] for i in keep]; q['lb']=q['lb'].copy()
fx=None
if 'fam' in sys.argv:
    X=[]; G,F,c,K,drop=fam.detect(q,ext=X,force='force' in sys.argv); M,b=fam.mat(F,n); z=fam.rep(q,M,b,drop); q=fam.addext(z,X); print('族: 写し',len(X),'式',len(F),'外す',len(drop),'形',q['A'].shape,q['A'].nnz)
C=[];B=[]; t0=time.time()
def add(a):
    v=mk(a); N_=q['A'].shape[1]
    for g,ii in zip(parts,idx):
        mm=np.full(len(g),np.inf); np.minimum.at(mm,ii,v); r=np.zeros(N_); r[x1]=1; r[Y]=a; r[g]=-mm; C.append(r); B.append(0.)
        s=r[:n]@xs; assert s>=-1e-6*1e5,('公開解で破れ',s)
add(np.zeros(3)); seen=set()
for it in range(N):
    M=sp.csr_matrix(np.array(C)); l=lp(fam.append(q,M,np.array(B)),tl=60); x=l[2]; print(it,'行',len(C),'LP',round(l[0],2),l[1],'x1',round(x[x1],1),'c',x[Y].round(3),round(time.time()-t0,1),flush=True)
    if l[1]!='Optimal': break
    pr=sum(x[np.array(g)][ii] for g,ii in zip(parts,idx)); o=np.argsort(-pr)[:400]; val=(R[o]-W[o]@x[Y]); k0=len(C); D=[]
    for t in o[np.argsort(-val.max(1))[[0,50,200,399]]]: D.append(W[t][np.argmax(R[t]-W[t]@x[Y])])
    for a in D+list(W[o[0]]):
        if tuple(a) not in seen: seen.add(tuple(a)); add(a)
    V=np.array(C)@x;
    if V[k0:].min()>-1e-4*abs(l[0]): print('止まった'); break
print('秒',round(time.time()-t0,1))
