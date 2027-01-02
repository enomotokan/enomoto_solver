"""追加 1 の手を 1 問で数える: python six.py <当方の前処理の後の MPS> [名前] → 1 行の JSON。
s1 = 何本もの係数をまとめて締める (HiGHS 1.11 HPresolve::strengthenInequalities を写した。MIT、https://github.com/ERGO-Code/HiGHS)、
s3 = gate 抽出 (「少なくとも 1 つ」の行の文字が表の上でどの 2 つも衝突 → ちょうど 1 つ。and = r → x_i が揃う形。考えは SCIP presol_gateextraction、Apache-2.0、文は写していない)、
s4 = 「少なくとも 1 つ」の行の短縮 (含意 a → b で a を落とす、ほかの行との自己包含)、s5 = y = a + (b - a) x (1 本の行の伝播だけで両側とも決まる組)。LP は元と手ごとの値"""
import sys,os,json,time; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from onemerge import *
EPS=1e-6
def strengthen(w,u,mv,cont):
    """Σ w y <= (Σ w u + cont) - mv, 0 <= y <= u 整数。戻り値: 締めた後の (残りの係数, 残りの mv)"""
    rc=list(w); up=list(u); n=len(w); ind=list(range(n)); small=max(100*EPS,EPS*mv)
    for _ in range(10000):
        if mv-cont<=small or not ind: break
        ind.sort(key=lambda i:(-rc[i],-i)); lam=mv-cont; cov=[]
        for i in reversed(ind):
            d=up[i]*rc[i]
            if up[i]<=1000 and rc[i]>small and lam-d<=small: cov.append(i)
            else: lam-=d
        if not cov or lam<=small: break
        big=[i for i in cov if rc[i]>1e-3]; al=min(rc[i] for i in big) if big else max(rc[i] for i in cov)
        rhs=max(np.ceil(lam/al-EPS),1.); co=[np.ceil(min(rc[i],lam)/al-1e-9) for i in cov]; su=-rhs+sum(up[i]*c for i,c in zip(cov,co))
        st=min(min(rc[i]/c for i,c in zip(cov,co)),mv/rhs); mv-=st*rhs; rc.append(st); up.append(su)
        for i,c in zip(cov,co): rc[i]-=st*c
        ind=[i for i in ind if rc[i]>EPS]+[len(rc)-1]
    return rc[:n],mv
def s1(m):
    A=m['A'].tocsr().copy(); A.sort_indices(); rl,ru=m['rl'].copy(),m['ru'].copy(); hit=nco=0; lim=max(1000,A.shape[1]//20)
    for i in range(A.shape[0]):
        s,e=A.indptr[i:i+2]
        if e-s<2 or e-s>lim or (rl[i]>-INF and ru[i]<INF): continue
        J=A.indices[s:e]; sg=1. if ru[i]<INF else -1.; v=A.data[s:e]*sg; l,u=m['lb'][J],m['ub'][J]; b=ru[i] if sg>0 else -rl[i]
        if (l==-INF).any() or (u==INF).any(): continue
        mv=float(np.where(v>0,v*u,v*l).sum()-b); I=m['I'][J]; d=u-l
        if mv<=EPS: continue
        cont=float((np.abs(v)*d)[~I].sum()); k=np.where(I&(d>EPS)&(np.abs(v)>EPS))[0]
        if not len(k) or mv-cont<=max(100*EPS,EPS*mv): continue
        rc,mw=strengthen(np.abs(v[k]).tolist(),d[k].tolist(),mv,cont); t=[(q,r) for q,r in zip(k,rc) if r>mw+max(EPS,1e-7*abs(v[q]))]
        if not t: continue
        hit+=1; nco+=len(t)
        for q,r in t:
            de=r-mw
            if v[q]>0: A.data[s+q]-=sg*de; b-=de*u[q]
            else: A.data[s+q]+=sg*de; b+=de*l[q]
        if sg>0: ru[i]=b
        else: rl[i]=-b
    q=dict(m,cn=None,rn=None); A.eliminate_zeros(); q['A']=A.tocsc(); q['rl'],q['ru']=rl,ru; return q,hit,nco
def clauses(m):
    A=m['A'].tocsr(); B=m['I']&(m['lb']==0)&(m['ub']==1); out=[]
    for i in range(A.shape[0]):
        J=A.indices[A.indptr[i]:A.indptr[i+1]]; V=A.data[A.indptr[i]:A.indptr[i+1]]
        if len(J)<2 or not B[J].all(): continue
        for sg,b in ((1,m['rl'][i]),(-1,-m['ru'][i])):
            if b==-INF: continue
            v=sg*V; r=b-v[v<0].sum()
            if r>1e-9 and np.abs(v).min()>=r-1e-9: out.append((i,[2*int(x)+(a<0) for x,a in zip(J,v)],m['rl'][i]==m['ru'][i]))
    return out
def rowof(L): return {f>>1:(-1. if f&1 else 1.) for f in L}, 1.-sum(f&1 for f in L)
def addrows(m,R):
    if not R: return m
    q=dict(m,cn=None,rn=None); r=[];c=[];d=[]
    for k,(L,lo,hi) in enumerate(R):
        D,_=rowof(L); r+=[k]*len(D); c+=list(D); d+=list(D.values())
    o=np.array([-sum(f&1 for f in L) for L,_,_ in R],float); q['A']=sp.vstack([m['A'],sp.csr_matrix((d,(r,c)),shape=(len(R),m['A'].shape[1]))]).tocsc()
    q['rl']=np.r_[m['rl'],o+[lo for _,lo,_ in R]]; q['ru']=np.r_[m['ru'],o+[hi for _,_,hi in R]]; return q
def s34(m,C,tl=20):
    cl,_,mem=C; cs=clauses(m); g=an=sh=sub=0; G=[]; T=[]; global TI; TI=[]; t0=time.time(); occ=collections.defaultdict(list)
    for k,(i,L,e) in enumerate(cs):
        for f in L: occ[f].append(k)
    S=[frozenset(L) for _,L,_ in cs]
    for k,(i,L,e) in enumerate(cs):
        if time.time()-t0>tl: break
        if len(L)>1000: continue
        nb=lambda f: set().union(*[cl[c] for c in mem.get(f,())]) if sum(len(cl[c]) for c in mem.get(f,()))<200000 else set(); N={f:nb(f) for f in L} if len(L)<=200 else None
        if N is None: continue
        if not e and len(L)>2 and all(set(L)-{f}<=N[f] for f in L): g+=1; G.append((L,-INF,1.))
        R=list(L)
        for f in L:                                       # f → h (h は同じ行) なら f は要らない: f と ¬h の衝突
            if len(R)>1 and any((h^1) in N[f] for h in R if h!=f): R.remove(f)
        if len(R)<len(L): sh+=1
        r0=len(R)
        for f in list(R):
            if len(occ[f^1])>200: continue
            if any(len(S[c])<=len(R) and (S[c]-{f^1})<=set(R)-{f} and c!=k for c in occ[f^1]): R.remove(f); S[k]=frozenset(R)
        if len(R)<r0: sub+=1
        if len(R)<len(L): T.append((R,1.,INF)); TI.append(-1 if e or m['rl'][i]>-INF and m['ru'][i]<INF else i)
        # and: 行 {r, ¬x_1..} と r → x_i。r ∈ L、ほかの文字 h の否定が x_i: r と h の衝突
        if len(L)>2 and not e and any(set(L)-{f}<=N[f] for f in L): an+=1
    return dict(clause=len(cs),gate=g,and_=an,short=sh,selfsub=sub,t=round(time.time()-t0,2)),G,T
def s5(m,maxlen=100):
    A=m['A'].tocsr(); B=m['I']&(m['lb']==0)&(m['ub']==1); lb,ub=m['lb'],m['ub']; K=[];Y=[];LO=[];HI=[]; tot=0
    for i in range(A.shape[0]):
        s,e=A.indptr[i:i+2]
        if e-s<2 or e-s>maxlen or tot>3e7: continue
        J=A.indices[s:e]; V=A.data[s:e]
        for sg,b in ((1,m['ru'][i]),(-1,-m['rl'][i])):
            if b==INF: continue
            v=sg*V; mn=np.where(v>0,v*lb[J],v*ub[J]).sum()
            if not mn>-1e25: continue
            sl=b-mn; x=np.where(B[J])[0]
            if not len(x): continue
            d=(sl-np.abs(v[x]))[:,None]/np.abs(v)[None,:]; w=(ub-lb)[J][None,:]; ok=(d<w-1e-7)&(d>-1e-7); ok[np.arange(len(x)),x]=False
            r,c=np.where(ok);
            if not len(r): continue
            dd=np.maximum(d[r,c],0); I=m['I'][J[c]]; dd=np.where(I,np.floor(dd+1e-6),dd); yy=J[c]; p=v[c]>0
            K.append(2*J[x[r]].astype(np.int64)+(v[x[r]]>0)); Y.append(yy); LO.append(np.where(p,lb[yy],ub[yy]-dd)); HI.append(np.where(p,lb[yy]+dd,ub[yy])); tot+=len(r)
    z=dict(b=0,i=0,c=0,pairs=0)
    if not K: return z
    K=np.concatenate(K);Y=np.concatenate(Y).astype(np.int64);LO=np.concatenate(LO);HI=np.concatenate(HI); n=A.shape[1]; key=K*n+Y; o=np.argsort(key,kind='stable'); key=key[o]; st=np.r_[0,np.where(np.diff(key))[0]+1]
    lo=np.maximum.reduceat(LO[o],st); hi=np.minimum.reduceat(HI[o],st); ke=key[st]; f=np.abs(hi-lo)<1e-7; D=dict(zip(ke[f].tolist(),lo[f].tolist())); ys=set()
    for k,a in D.items():
        x2,y=divmod(k,n)
        if x2&1: continue
        b=D.get((x2|1)*n+y)
        if b is not None and abs(a-b)>1e-7: z['pairs']+=1; ys.add(y)
    for y in ys: z['b' if B[y] else 'i' if m['I'][y] else 'c']+=1
    return z
def form4(m,C):
    """短縮した行に置き換えた問題 (等式の行は残して足すだけ)"""
    _,_,T=s34(m,C,tl=60); k=np.setdiff1d(np.arange(m['A'].shape[0]),[i for i in TI if i>=0]); q=dict(m,cn=None,rn=None); q['A']=m['A'].tocsr()[k].tocsc(); q['rl']=m['rl'][k]; q['ru']=m['ru'][k]; return addrows(q,T)
if __name__=='__main__':
    p=sys.argv[2] if len(sys.argv)>2 else os.path.basename(sys.argv[1]); m=read(sys.argv[1]); r=dict(p=p,size=[*m['A'].shape,int(m['A'].nnz)]); pr=lambda: print(json.dumps(r),flush=True)
    t=time.time(); a,h,n=s1(m); r['s1']=dict(rows=h,coefs=n,t=round(time.time()-t,2)); C=cliques(m,tl=10); d,G,T=s34(m,C); r['s34']=d; t=time.time(); r['s5']=dict(s5(m),t=round(time.time()-t,2))
    if h or G or T:
        z=lp(m,tl=60); r['lp']=[z[0] if z[1]=='Optimal' else None]
        for k,q in (('s1',a if h else None),('s3',addrows(m,G) if G else None),('s4',addrows(m,T) if T else None)):
            if q is not None and z[1]=='Optimal': w=lp(q,tl=60); r['lp_'+k]=w[0] if w[1]=='Optimal' else w[1]
    pr()
