"""2 つ以上の選びの組 S_1..S_r (ちょうど 1 つ) のリテラルが同時に真のときだけ効く行の束ね: python3 multi.py 問題 [LP の秒] → JSON。
行を (Y = ほかの列, 組の並び) で集め、リテラルの並びが直積を全部おおう束だけ使う (おおわない並びでは y が箱だけになるので、箱が有限なら箱の最小を使う)。
式: 組 S_q と向き g ごとに  g·y >= Σ_{k∈S_q} ℓ_k · min_{t∋k} min{g·y : 箱, 並び t の行}。中の最小は、行 1 本ずつの双対の下界 (安全な値) で、g は行の向き。
証明: 真の並び t は 1 つで、y は t の行と箱を満たす。"""
import sys; sys.path.insert(0,'.')
from lib import *
import json,time,fam
def detect(m,tl=60):
    t0=time.time(); G,B=fam.groups(m); G=[(g,e) for g,e in G if e and len(g)>1]; inG=collections.defaultdict(dict)
    for k,(g,_) in enumerate(G):
        for z,s in g: inG[z][k]=s
    A=m['A'].tocsr(); ip,ix,va=A.indptr,A.indices,A.data; lb,ub=m['lb'],m['ub']; K=collections.defaultdict(lambda: collections.defaultdict(list)); cut=False
    for i in np.flatnonzero((np.diff(ip)>=3)&(np.diff(ip)<=40)):
        if time.time()-t0>tl: cut=True; break
        J=ix[ip[i]:ip[i+1]].tolist(); Vv=va[ip[i]:ip[i+1]].tolist(); z=[(j,v) for j,v in zip(J,Vv) if j in inG]; y=[(j,v) for j,v in zip(J,Vv) if j not in inG]
        if len(z)<2 or not y or len(z)>6: continue
        for sg,b in ((1,m['rl'][i]),(-1,-m['ru'][i])):
            if b<=-1e20: continue
            bm=sum(sg*v*(lb[j] if sg*v>0 else ub[j]) for j,v in y); on=b; lit=[]   # リテラルは行を強くする側の値
            for j,v in z: s=1 if sg*v<0 else -1; lit.append((j,s)); on-=sg*v if s>0 else 0.
            if not bm<on-1e-9*max(1,abs(on)): continue
            if bm>-np.inf and any(bm<on-abs(v)-1e-6*max(1,abs(on)) for _,v in z): continue   # どれか偽なら箱だけで成り立つ、本当の大 M だけ (箱が無限なら問わない)
            gs=[]
            for (j,s) in lit:
                c=[k for k,t in inG[j].items() if t==s and k not in gs and not any((a,t2) in G[k][0] or (a,-t2) in G[k][0] for a,t2 in lit if a!=j)]
                if not c: break
                gs.append(max(c,key=lambda k:len(G[k][0])))
            if len(gs)<len(lit): continue
            o=sorted(range(len(gs)),key=lambda q:gs[q]); K[tuple(sorted(j for j,_ in y)),tuple(gs[q] for q in o)][tuple(lit[q] for q in o)].append(({j:sg*v for j,v in y},on,int(i)))
    return G,K,cut
def rows(m,G,K,mx=40,xs=None):
    """mx: 1 つの束で使う向きの数の上限 (この数えの手間を抑えるためだけの値)"""
    F=[]; lb,ub=m['lb'],m['ub']; st=[]
    for (Y,gs),T in K.items():
        full=int(np.prod([len(G[g][0]) for g in gs])); ts=list(T); lo,hi=lb[list(Y)],ub[list(Y)]; r=max(map(len,T.values())); st.append((len(Y),[len(G[g][0]) for g in gs],len(T)/full,r))
        W=np.array([[[T[t][min(q,len(T[t])-1)][0].get(c,0.) for c in Y] for q in range(r)] for t in ts]); R=np.array([[T[t][min(q,len(T[t])-1)][1] for q in range(r)] for t in ts])
        D=W.reshape(-1,len(Y)); D=D/abs(D).max(1,keepdims=True); D=np.unique(D.round(12),axis=0); D=D[np.linspace(0,len(D)-1,min(mx,len(D))).astype(int)]; E=np.eye(len(Y)); D=np.unique(np.vstack([D,E,-E]),axis=0)
        bi=(m['I'][list(Y)]&(lo==0)&(hi==1))
        for g in D:
            with np.errstate(invalid='ignore'):
                box=float(np.where(g==0,0.,g*np.where(g>0,lo,hi)).sum()); v=np.full(len(ts),box); v[~np.isfinite(v)]=-np.inf
                for q in range(r):   # 双対の下界: μ w_q >= 0 倍 + 箱。μ は各列の比
                    for c in range(len(Y)):
                        mu=np.where(W[:,q,c]*g[c]>0,g[c]/np.where(W[:,q,c]==0,1,W[:,q,c]),0.); w=g-mu[:,None]*W[:,q]; w[:,c]=0; v=np.maximum(v,np.where(mu>0,mu*R[:,q]+np.where(w==0,0.,w*np.where(w>0,lo,hi)).sum(1),-np.inf))
            for p,k in enumerate(gs):
                mm={l:np.inf for l in G[k][0]}; cn=collections.Counter(t[p] for t in ts)
                for t,x in zip(ts,v): mm[t[p]]=min(mm[t[p]],x)
                f=full//len(mm); a={l:(x if cn[l]==f else min(x,box)) for l,x in mm.items()}
                if min(a.values())==-np.inf or max(a.values())<=box+1e-9*max(1,abs(box)): continue
                c=collections.defaultdict(float); rh=0.
                for (z,s),x in a.items():
                    if s>0: c[z]-=x
                    else: rh+=x; c[z]+=x
                for j,x in zip(Y,g.tolist()): c[j]+=x
                F.append(({j:x for j,x in c.items() if x},rh))
    return F,st
if __name__=='__main__':
    p=sys.argv[1]; m=read(f'../mps/{p}.mps.gz'); m,_=fam.merge(m); t=time.time(); G,K,cut=detect(m); F,st=rows(m,G,K) if K else ([],[]); r=dict(p=p,fam=len(K),rows=len(F),st=sorted(st,key=lambda s:-np.prod(s[1]))[:3],full=sum(s[2]==1 for s in st),det=round(time.time()-t,2),cut=cut)
    if F:
        M,b=fam.mat(F,len(m['c'])); x=fam.solution(p,m)
        if x is not None: r['opt']=float(m['c']@x+m['off']); w=(b-M@x)/np.maximum(1,np.maximum(np.array(abs(M).max(axis=1).todense()).ravel(),abs(b))); r['bad']=int((w>1e-5).sum()); r['worst']=float(w.max())
        if len(sys.argv)>2: tl=float(sys.argv[2]); r['lp0']=lp(m,tl=tl)[:2]; r['lp1']=lp(fam.append(m,M,b),tl=tl)[:2]
    print(json.dumps(r))
