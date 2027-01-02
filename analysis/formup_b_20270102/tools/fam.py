"""選びの組の族の 1 つの検出 (fuzzU の式の一般形)。組 S (リテラル ℓ_k のちょうど 1 つ、または高々 1 つが真) と S の外の列 Y (1〜2 本) だけの行を集め、
k を選んだときの行 (ほかの ℓ は 0) を g·y >= d_k と読む。全部の行の向き g0 で   g0·y >= Σ_k ℓ_k m_k、m_k = min{ g0·y : 箱, k の行 }   (高々 1 つの組は「どれも偽」の m も入れる)。
証明: 真の ℓ_k が 1 つあり、y はその k の行と箱を満たすので g0·y >= m_k。0-1 の y は値を並べて min を取る (整数性を使う)。元の大 M・束ねた大 M・表の形を全部含む。
python3 fam.py 問題 [LP の秒] [MPS の出力] [pre] → JSON 1 行。LP で破れた行だけを足し、止まるまで回す。足した全部の行を公開解でも見る。"""
import sys; sys.path.insert(0,'.')
from lib import *
import scipy.sparse.csgraph
import gzip,json,os,time
BIG=1e9
def groups(m):
    A=m['A'].tocsr(); ip,ix,va=A.indptr,A.indices,A.data; B=m['I']&(m['lb']==0)&(m['ub']==1); G={}
    nn=np.repeat(np.arange(A.shape[0]),np.diff(ip)); ok=np.ones(A.shape[0],bool); np.logical_and.at(ok,nn,B[ix]&(abs(va)==1))
    for i in np.flatnonzero(ok&(np.diff(ip)>=2)):
        j=ix[ip[i]:ip[i+1]]; v=va[ip[i]:ip[i+1]]; p=int((v>0).sum()); q=len(v)-p
        for s,lo,hi,neg in ((1,m['rl'][i],m['ru'][i],q),(-1,-m['ru'][i],-m['rl'][i],p)):
            if abs(hi-(1-neg))<1e-9: k=frozenset((int(a),int(s*b)) for a,b in zip(j,v)); G[k]=G.get(k,False) or abs(lo-hi)<1e-9; break   # ℓ=(列, +1: z, -1: 1-z)
    return list(G.items()),B
def verts(C,lo,hi,bi):
    """{y: 箱, a·y >= d (C)} の頂点の配列 (空なら None)。0-1 の y は値ごとに切る。下に有界でない箱は ±BIG で切り、そこが最小なら使わない"""
    if len(lo)==1:
        l,h=max(lo[0],-BIG),min(hi[0],BIG)
        for a,d in C:
            if a[0]>0: l=max(l,d/a[0])
            elif a[0]<0: h=min(h,d/a[0])
            elif d>1e-9: return None
        if bi[0]: l,h=np.ceil(l-1e-6),np.floor(h+1e-6)
        return None if l>h+1e-9*max(1,abs(h)) else np.array([[l],[h]])
    for t in (0,1):
        if bi[t]:
            o=1-t; R=[]
            for y in (0.,1.):
                if lo[t]<=y<=hi[t]:
                    V=verts([((a[o],),d-a[t]*y) for a,d in C],(lo[o],),(hi[o],),(bi[o],))
                    if V is not None: W=np.empty((len(V),2)); W[:,o]=V[:,0]; W[:,t]=y; R.append(W)
            return np.vstack(R) if R else None
    l=[max(x,-BIG) for x in lo]; u=[min(x,BIG) for x in hi]; P=[(l[0],l[1]),(u[0],l[1]),(u[0],u[1]),(l[0],u[1])]
    for a,d in C:   # 箱を半平面で順に切る
        Q=[]; f=[a[0]*x+a[1]*y-d for x,y in P]; e=1e-9*max(1,abs(d))
        for i in range(len(P)):
            p,q,fp,fq=P[i-1],P[i],f[i-1],f[i]
            if (fp>e and fq<-e) or (fp<-e and fq>e): t=fp/(fp-fq); Q.append((p[0]+t*(q[0]-p[0]),p[1]+t*(q[1]-p[1])))
            if fq>=-e: Q.append(q)
        P=Q
        if not P: return None
    return np.array(P)
def detect(m,tl=60,ext=None,force=False):
    """ext にリストを渡すと、行の形の非零 (向き × k) が写しの形の非零より多い組を、行でなく (組, Y, 等式か, k ごとの行) としてそこへ入れる"""
    t0=time.time(); G,B=groups(m); A=m['A'].tocsr(); ip,ix,va=A.indptr,A.indices,A.data; ln=np.diff(ip); inG=collections.defaultdict(list)
    for k,(g,_) in enumerate(G):
        for z,s in g: inG[z].append(k)
    cols=[{z:s for z,s in g} for g,_ in G]; K=collections.defaultdict(list); mxg=max((len(g) for g,_ in G),default=0); cut=False
    for i in np.flatnonzero((ln>=2)&(ln<=mxg+2)):
        if i%256==0 and time.time()-t0>tl: cut=True; break
        j=ix[ip[i]:ip[i+1]].tolist(); cn=collections.Counter(k for z in j for k in inG.get(z,()))
        for k,c in cn.items():
            if len(j)-c in (1,2):
                Y=tuple(sorted(z for z in j if z not in cols[k]))
                if not all(B[y] for y in Y): K[k,Y].append(int(i))
    F=[]; free=set(); fix=set()
    for (k,Y),L in K.items():
        if time.time()-t0>tl: cut=True; break
        g,eq=G[k]; ks=[l for l in g]+([] if eq else [None]); pos={l[0]:(q,l[1]) for q,l in enumerate(g)}; C=[[] for _ in ks]; D=[]; src=[]
        lo=[m['lb'][y] for y in Y]; hi=[m['ub'][y] for y in Y]; bi=[bool(B[y]) for y in Y]
        if len(Y)==1: bi=[bool(m['I'][Y[0]])]
        for i in L:
            row=dict(zip(ix[ip[i]:ip[i+1]].tolist(),va[ip[i]:ip[i+1]].tolist())); base=sum(v for z,v in row.items() if z in pos and pos[z][1]<0)
            for sg,b in ((1,m['rl'][i]),(-1,-m['ru'][i])):
                if b<=-1e20: continue
                a=tuple(sg*row[y] for y in Y); n=max(map(abs,a)); D.append([q/n for q in a]); bm=sum(q*(l if q>0 else h) for q,l,h in zip(a,lo,hi)); d0=b-sg*base; S=set(); e=np.full(len(ks),d0); src.append((i,sg,e))
                for z,v in row.items():
                    if z in pos:
                        q,s=pos[z]; S.add(q); d=d0-sg*s*v; e[q]=d
                        if bm<d-1e-9*max(1,abs(d)): C[q].append((a,d))
                e/=n
                if bm<d0-1e-9*max(1,abs(d0)):
                    for q in range(len(ks)):
                        if q not in S: C[q].append((a,d0))
        V=[verts(c,lo,hi,bi) for c in C]
        if len(Y)==2 and bi[0]!=bi[1]:   # 0-1 の y と連続の w: k ごとに y=0,1 での w の端を結ぶ向き (niemur の型)
            o=int(bi[0]); e=1-o
            for W in V:
                if W is None: continue
                W0,W1=W[W[:,e]==0][:,o],W[W[:,e]==1][:,o]
                if len(W0) and len(W1):
                    for sg in (1.,-1.):
                        w0,w1=(sg*W0).min(),(sg*W1).min()
                        if max(abs(w0),abs(w1))<BIG*.99: a=[0.,0.]; a[o]=sg; a[e]=w0-w1; n=max(map(abs,a)); D.append([q/n for q in a])
        D,inv=np.unique(np.round(D,12),axis=0,return_inverse=True); inv=inv.ravel(); by=collections.defaultdict(list)
        for q,t in enumerate(src): by[int(inv[q])].append(t)
        M=np.full((len(D),len(ks)),np.nan)
        for q,W in enumerate(V):
            if W is None: continue
            X=D@W.T; at=X.argmin(1); M[:,q]=np.where(abs(np.where(D!=0,W[at],0)).max(1)>=BIG*.99,-np.inf,X.min(1))
        if np.isnan(M).all(): continue
        safe=eq or V[-1] is not None; gone=set()
        for l,W in zip(ks,V):   # k の行と箱が両立しない: ℓ_k = 0
            if W is None and l is not None: gone.add(l)
        if ext is not None and len(Y)==2 and safe:
            bnd=sum(abs(v)<1e20 for v in lo+hi); nz=sum(3*len(c)+2*bnd for c in C)+2*len(ks)
            f=np.isfinite(M).all(1)|np.isnan(M).any(1); gain=[d for di,(d,mm) in enumerate(zip(D,M)) if f[di] and not(len(by[di])==1 and (mm<=by[di][0][2]+1e-7*np.maximum(1,abs(mm))).all())]
            if gain and (force or len(gain)*len(ks)>nz) and np.isfinite(lo+hi).all(): fix|=gone; free.update((i,sg) for i,sg,_ in src); ext.append((g,Y,eq,C,lo,hi)); continue
        for di,(d,mm) in enumerate(zip(D,M)):
            f=mm[~np.isnan(mm)]
            if f.min()==-np.inf or f.max()<=sum(q*(l if q>0 else h) for q,l,h in zip(d.tolist(),lo,hi) if q)+1e-9:   # 箱だけで言える (下に有界でなければ何も出さない)
                if f.min()>-np.inf and safe: fix|=gone; free.update((i,sg) for i,sg,_ in by[di])
                continue
            w=by[di]; ok=~np.isnan(mm)
            if len(w)==1 and (mm[ok]<=w[0][2][ok]+1e-7*np.maximum(1,abs(mm[ok]))).all(): continue   # 元の行そのもの
            mm=np.where(np.isnan(mm),f.max(),mm); fix|=gone; r=0.
            if safe: free.update((i,sg) for i,sg,_ in w)
            r=0. if eq else float(mm[-1]); c=collections.defaultdict(float); rh=r
            if eq: r=float(collections.Counter(mm.tolist()).most_common(1)[0][0]); rh=r   # Σℓ=1 なので最も多い m を右辺へ移し、行を短くする
            for l,v in zip(g,mm.tolist()):
                v-=r
                if l[1]>0: c[l[0]]-=v
                else: rh+=v; c[l[0]]+=v
            for y,a in zip(Y,d.tolist()): c[y]+=a
            F.append(({j:v for j,v in c.items() if abs(v)>1e-12},rh,len(Y),len(w)))
    F+=[({z:-float(s)},0. if s>0 else 1.,0,0) for z,s in fix]
    drop=[i for i in {i for i,_ in free} if all((i,sg) in free or b<=-1e20 for sg,b in ((1,m['rl'][i]),(-1,-m['ru'][i])))]
    return G,F,cut,K,drop
def merge(m):
    """2 列の等式 a x + b y = r で x_j = al_j x_rep + be_j とまとめる (代表は 0-1 を先に選ぶ)。整数性が代表から言えない枝は使わない。戻りは (問題, 代表の列)"""
    A=m['A'].tocsr(); ip,ix,va=A.indptr,A.indices,A.data; n=len(m['c']); I=m['I']; B=I&(m['lb']>=0)&(m['ub']<=1); adj=collections.defaultdict(list)
    for i in np.flatnonzero((np.diff(ip)==2)&(m['rl']==m['ru'])):
        s=ip[i]; p,q=int(ix[s]),int(ix[s+1]); a,b,r=va[s],va[s+1],m['rl'][i]
        if a and b: adj[p].append((q,-a/b,r/b)); adj[q].append((p,-b/a,r/a))
    if not adj: return m,np.arange(n)
    al=np.ones(n); be=np.zeros(n); g=np.full(n,-1); rep=[]; it=lambda v: abs(v-round(v))<1e-9
    for j in sorted(range(n),key=lambda j:(not B[j],not I[j],j)):
        if g[j]>=0: continue
        k=len(rep); rep.append(j); g[j]=k; st=[j]
        while st:
            u=st.pop()
            for v,a,b in adj.get(u,()):
                if g[v]>=0: continue
                na,nb=a*al[u],a*be[u]+b
                if (I[v] and not(I[j] and it(na) and it(nb))) or not 1e-7<abs(na)<1e7: continue
                if I[v]: na,nb=round(na),round(nb)
                g[v]=k; al[v]=na; be[v]=nb; st.append(v)
    k=len(rep); T=sp.csr_matrix((al,(np.arange(n),g)),shape=(n,k)); lo=np.where(al>0,(m['lb']-be)/al,(m['ub']-be)/al); hi=np.where(al>0,(m['ub']-be)/al,(m['lb']-be)/al); lb=np.full(k,-INF); np.maximum.at(lb,g,lo); ub=np.full(k,INF); np.minimum.at(ub,g,hi); rI=I[rep]
    lb[rI]=np.ceil(lb[rI]-1e-6); ub[rI]=np.floor(ub[rI]+1e-6); q=dict(m); M=(A@T).tocsr(); M.data[abs(M.data)<1e-10]=0; M.eliminate_zeros(); d=A@be; rl,ru=m['rl']-d,m['ru']-d
    e=np.flatnonzero((np.diff(M.indptr)>0)|(rl>1e-6)|(ru<-1e-6)); q.update(A=M[e].tocsc(),rl=rl[e],ru=ru[e],rn=[m['rn'][i] for i in e],c=T.T@m['c'],off=m['off']+float(m['c']@be),lb=lb,ub=ub,I=rI,cn=[m['cn'][j] for j in rep]); return q,np.array(rep)
def mat(F,n):
    I=np.repeat(np.arange(len(F)),[len(f[0]) for f in F]); return sp.csr_matrix((np.array([v for f in F for v in f[0].values()]),(I,np.array([j for f in F for j in f[0]],int))),shape=(len(F),n)),np.array([f[1] for f in F])
def append(m,M,b):
    q=dict(m); q['A']=sp.vstack([m['A'],M]).tocsc(); q['rl']=np.r_[m['rl'],b]; q['ru']=np.r_[m['ru'],np.full(len(b),INF)]; q['rn']=m['rn']+[f'F{i}' for i in range(len(b))]; return q
def rep(m,M,b,drop):
    k=np.setdiff1d(np.arange(len(m['rl'])),drop); q=dict(m); q['A']=m['A'].tocsr()[k]; q['rl']=m['rl'][k]; q['ru']=m['ru'][k]; q['rn']=[m['rn'][i] for i in k]; return append(q,M,b)
def addext(q,X):
    """写し: y = Σ_k y_k、a·y_k >= d ℓ_k (k の行)、lo ℓ_k <= y_k <= hi ℓ_k。ℓ=1-z は定数を右辺へ移す"""
    n=len(q['c']); I=[];J=[];V=[];rl=[];ru=[];k=0; lb=[];ub=[]
    def row(t,l,u):
        nonlocal k
        for j,v in t: I.append(k);J.append(j);V.append(v)
        rl.append(l);ru.append(u);k+=1
    for g,Y,eq,C,lo,hi in X:
        ks=list(g)+([] if eq else [None]); S=[[],[]]
        for l,c in zip(ks,C):
            a=n+len(lb); lb+=[min(0,v) for v in lo]; ub+=[max(0,v) for v in hi]; S[0].append(a); S[1].append(a+1)
            for h,d in list(c)+[((1.,0.),lo[0]),((-1.,0.),-hi[0]),((0.,1.),lo[1]),((0.,-1.),-hi[1])]:   # h·y_k - d ℓ >= 0
                t=[(a+o,h[o]) for o in (0,1) if h[o]]
                if l is None: row(t+[(z,d*s) for z,s in g if d],d-d*sum(s<0 for z,s in g) if d else 0.,INF)   # ℓ = 1-Σℓ_k
                elif l[1]>0: row(t+[(l[0],-d)] if d else t,0.,INF)
                else: row(t+[(l[0],d)] if d else t,d,INF)
        for o in (0,1): row([(Y[o],-1.)]+[(j,1.) for j in S[o]],0.,0.)
    N=len(lb); A=sp.hstack([q['A'],sp.csc_matrix((len(q['rl']),N))]); z=dict(q); z['A']=sp.vstack([A,sp.csr_matrix((V,(I,J)),shape=(k,n+N))]).tocsc(); z['rl']=np.r_[q['rl'],rl]; z['ru']=np.r_[q['ru'],ru]; z['rn']=q['rn']+[f'X{i}' for i in range(k)]
    z.update(c=np.r_[q['c'],np.zeros(N)],lb=np.r_[q['lb'],lb],ub=np.r_[q['ub'],ub],I=np.r_[q['I'],np.zeros(N,bool)],cn=q['cn']+[f'Xc{i}' for i in range(N)]); return z
def solution(p,m):
    f=f'../sol/{p}.1.sol.gz'
    if not os.path.exists(f): return None
    d={nm:j for j,nm in enumerate(m['cn'])}; x=np.zeros(len(m['c']))
    for l in gzip.open(f,'rt'):
        t=l.split()
        if len(t)>=2 and t[0] in d: x[d[t[0]]]=float(t[1])
    return x
if __name__=='__main__':
    p=sys.argv[1]; tl=float(sys.argv[2]) if len(sys.argv)>2 else 0; out=sys.argv[3] if len(sys.argv)>3 and sys.argv[3]!='-' else None; m=read(p if p.endswith('.mps') else f'../mps/{p}.mps.gz'); p=os.path.basename(p)
    if 'pre' in sys.argv: m=hpre(m)
    m,_=merge(m)
    t=time.time(); G,F,cut,K,drop=detect(m); r=dict(p=p,n=len(m['c']),m=m['A'].shape[0],gub=len(G),fam=len(K),multi=sum(len(v)>1 for v in K.values()),rows=len(F),y2=sum(f[2]==2 for f in F),merge=sum(f[3]>1 for f in F),tight=sum(f[3]==1 for f in F),new=sum(f[3]==0 for f in F),drop=len(drop),det=round(time.time()-t,2),cut=cut)
    if F:
        M,b=mat(F,len(m['c'])); x=solution(p,m) if 'pre' not in sys.argv else None
        if x is not None: r['opt']=float(m['c']@x+m['off']); nrm=np.array(abs(M).max(axis=1).todense()).ravel(); w=(b-M@x)/np.maximum(1,np.maximum(nrm,abs(b))); r['bad']=int((w>1e-5).sum()); r['worst']=float(w.max())
        if tl:
            t=time.time(); v=lp(m,tl=tl); r['lp0']=v[0]; r['st']=v[1]
            if v[1]=='Optimal': w=lp(append(m,M,b),tl=2*tl); r['lp1']=w[0]; r['st1']=w[1]; w=lp(rep(m,M,b,drop),tl=2*tl); r['lp2']=w[0]; r['st2']=w[1]
            r['lpt']=round(time.time()-t,1);
            if out: write(append(m,M,b),out+'.F.mps'); write(rep(m,M,b,drop),out+'.FR.mps'); write(m,out+'.F0.mps')
    print(json.dumps(r),flush=True)
