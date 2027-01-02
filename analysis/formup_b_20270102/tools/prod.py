"""積の束ね P: 「x + Σ_k の選び (Σ_S z = 1)」で w を下から抑える大 M の行  w >= L(z) - U(1-x)  (w >= 0) を束ねる。
(a) 1 本の w に値が K 通り: t in {a_k} ごとに  w >= t x - Σ_k (t-a_k)^+ z_k。
(b) 同じ x・同じ S で w_k >= a_k (x + z_k - 1) が k in T にある:  Σ_T w_k/a_k >= x - Σ_{S\\T} z_k。
証明: x=1 で選ばれたのが k なら左辺は a_k (b では 1) 以上、x=0 なら右辺 <= 0。(a) は x が 0-1 のときだけ使う (U > a_k だと、x が分数のとき元の行は a_k x まで言わない)。(b) は x が [0,1] の連続でもよい。
python3 prod.py 問題 [LP の秒] → JSON 1 行"""
import sys; sys.path.insert(0,'.')
from lib import *
import json,time
def detect(m):
    A=m['A'].tocsr(); M,n=A.shape; I=m['I']; lb,ub,rl,ru=m['lb'],m['ub'],m['rl'],m['ru']; B=I&(lb==0)&(ub==1); U01=(lb==0)&(ub==1)
    ip,ix,va=A.indptr,A.indices,A.data; ln=np.diff(ip); par={}
    def f(a):
        while a in par: a=par[a]
        return a
    nn=np.repeat(np.arange(M),ln)
    allB=np.ones(M,bool); np.logical_and.at(allB,nn,B[ix]); one=np.ones(M,bool); np.logical_and.at(one,nn,va==1)
    for i in np.flatnonzero((ln==2)&(rl==0)&(ru==0)):
        s=ip[i]
        if va[s]==-va[s+1]:
            a,b=sorted((f(int(ix[s])),f(int(ix[s+1]))))
            if a!=b: par[b]=a
    gub=[frozenset(f(int(j)) for j in ix[ip[i]:ip[i+1]]) for i in np.flatnonzero(allB&one&(rl==1)&(ru==1)&(ln>=2))]
    gub=list(set(g for g,i in zip(gub,np.flatnonzero(allB&one&(rl==1)&(ru==1)&(ln>=2))) if len(g)==ln[i]));  # まとめた後に同じ列が重なる選びは使わない
    inG=collections.defaultdict(list)
    for k,g in enumerate(gub):
        for z in g: inG[z].append(k)
    ax=x01={f(int(j)) for j in np.flatnonzero(U01)}
    xint={f(int(j)) for j in np.flatnonzero(B)}; nonneg=lb>=0; a_=[];b_=collections.defaultdict(dict)
    # 上限 1 の [0,1] の連続列: x<=y (y は 0-1) の行からも分かるものを足す
    for i in np.flatnonzero((ln==2)):
        s=ip[i]; v0,v1=va[s],va[s+1]
        if v0==-v1:
            p,q=int(ix[s]),int(ix[s+1])
            if ru[i]==0: hi,lo=((p,q) if v0>0 else (q,p))
            elif rl[i]==0: hi,lo=((q,p) if v0>0 else (p,q))
            else: continue
            if lb[hi]>=0 and U01[lo]: x01.add(f(hi))
    gl=[len(g) for g in gub]
    for i in np.flatnonzero((ln>=3)&(ln<=60)):
        for sg,b in ((1,rl[i]),(-1,-ru[i])):
            if not(-1e20<b<0): continue
            j=ix[ip[i]:ip[i+1]]; v=sg*va[ip[i]:ip[i+1]]; P=np.flatnonzero(v>0)
            if len(P)!=1: continue
            w=int(j[P[0]]); k0=v[P[0]]
            if not nonneg[w]: continue
            U=-b/k0; rest=[(f(int(q)),-c/k0) for q,c in zip(j,v) if q!=w]
            for x,c in rest:
                if abs(c-U)>1e-9*U or x not in x01: continue
                z={q:a for q,a in rest if q!=x}
                if len(z)!=len(rest)-1 or not z: continue
                ks=set.intersection(*[set(inG.get(q,())) for q in z])
                ks=[k for k in ks if x not in gub[k]]
                if not ks: continue
                if len(z)==1 :
                    q,a=next(iter(z.items()))
                    if abs(a-U)<1e-9*U:
                        for k in ks: b_[x,k].setdefault(q,(w,a,int(i)))
                else:
                    k=min(ks,key=lambda k:gl[k]); mx=max(z.values())
                    if mx<=U*(1+1e-9) and x in xint: a_.append((w,x,k,z))
    return gub,a_,b_
def rows(gub,a_,b_):
    R=[]
    for w,x,k,z in a_:
        a={q:z.get(q,0.) for q in gub[k]}
        for t in sorted(set(a.values()))[:-1]:
            if t>0: R.append(({w:1.,x:-t,**{q:t-s for q,s in a.items() if s<t}},0.))
    for (x,k),T in b_.items():
        if len(T)>=2:
            d=collections.Counter({x:-1.}); 
            for q,(w,a,_) in T.items(): d[w]+=1./a
            for q in gub[k]:
                if q not in T: d[q]+=1.
            R.append((dict(d),0.))
    return R
def replace(m,gub,b_):
    """置き換えの形: S の全部の k に a_k = 1 の積があり、w_k <= x と w_k <= z_k の行もあるとき、Σ_k w_k = x を足し、w_k >= x + z_k - 1 と w_k <= x の行を外す。
    z は整数なので元の行は w_k = x z_k と同じ。足した後は w_k <= z_k で選ばれない k が 0、残る 1 つが x になり、やはり w_k = x z_k。"""
    A=m['A'].tocsr(); ip,ix,va=A.indptr,A.indices,A.data; par={}
    def f(a):
        while a in par: a=par[a]
        return a
    L=np.diff(ip)==2; rl,ru=m['rl'],m['ru']
    for i in np.flatnonzero(L&(rl==0)&(ru==0)):
        s=ip[i]
        if va[s]==-va[s+1]:
            a,b=sorted((f(int(ix[s])),f(int(ix[s+1]))))
            if a!=b: par[b]=a
    le={}
    for i in np.flatnonzero(L&(rl!=ru)):
        s=ip[i]; v0,v1=va[s],va[s+1]; p,q=int(ix[s]),int(ix[s+1])
        if v0!=-v1: continue
        if ru[i]==0 and rl[i]==-INF: le[(p,q) if v0>0 else (q,p)]=int(i)
        elif rl[i]==0 and ru[i]==INF: le[(q,p) if v0>0 else (p,q)]=int(i)
    le2=collections.defaultdict(list)
    for (a,b),i in le.items(): le2[a,f(b)].append(i)
    R=[];drop=set();used={}
    for (x,k),T in b_.items():
        if set(T)!=set(gub[k]) or any(a!=1 or (w,x) not in le2 or (w,q) not in le2 for q,(w,a,_) in T.items()): continue
        R.append(({x:-1.,**{w:1. for w,_,_ in T.values()}},0.)); drop|={i for _,_,i in T.values()}|{i for w,_,_ in T.values() for i in le2[w,x]}
    if not R: return None,0
    keep=np.setdiff1d(np.arange(A.shape[0]),sorted(drop)); q=dict(m); q['A']=A[keep].tocsc(); q['rl']=rl[keep]; q['ru']=ru[keep]; q['rn']=[m['rn'][i] for i in keep]; M=len(keep); q=append(q,R,'E'); q['ru'][M:]=0.; return q,len(drop)
def append(m,R,tag='P'):
    n=len(m['c']); ri=[];ci=[];v=[]
    for i,(d,_) in enumerate(R):
        for a,b in d.items(): ri.append(i); ci.append(a); v.append(b)
    q=dict(m); q['A']=sp.vstack([m['A'],sp.csr_matrix((v,(ri,ci)),shape=(len(R),n))]).tocsc(); q['rl']=np.r_[m['rl'],[b for _,b in R]]; q['ru']=np.r_[m['ru'],[INF]*len(R)]; q['rn']=m['rn']+[f'{tag}{i}' for i in range(len(R))]; return q
if __name__=='__main__':
    p=sys.argv[1]; m=read(f'../mps/{p}.mps.gz'); t=time.time(); g,a,b=detect(m); R=rows(g,a,b); r=dict(p=p,n=len(m['c']),m=m['A'].shape[0],gub=len(g),a=len(a),b=sum(len(T)>=2 for T in b.values()),rows=len(R),det=round(time.time()-t,2))
    if R and len(sys.argv)>2:
        tl=float(sys.argv[2]); r['lp0']=lp(m,tl=tl)[:2]; q=append(m,R); r['lp1']=lp(q,tl=tl)[:2]
        if len(sys.argv)>3: write(q,f'{p}.P.mps')
        q,k=replace(m,g,b); r['dropped']=k
        if q is not None:
            r['lp2']=lp(q,tl=tl)[:2]
            if len(sys.argv)>3: write(q,f'{p}.R.mps')
    print(json.dumps(r),flush=True)
