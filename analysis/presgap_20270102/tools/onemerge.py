"""「x = 1 なら 線形の式 f >= a (<= b)」の行を、高々 1 つ (ちょうど 1 つ) の組の上で 1 本にまとめる手と、「0 か 2」の点の分け。
クリーク: 行 (係数 > 余裕の半分) と、つり合いの行 Σ_P x = Σ_N x (片側がクリークに入れば反対側もクリーク)。衝突は「同じクリークに入る」で見る (組を全部は書かない)。文字 2j = x、2j+1 = 1-x。"""
import time
from lib import *
def cliques(m, tl=30, new=None):
    new=[] if new is None else new
    A=m['A'].tocsr(); B=m['I']&(m['lb']==0)&(m['ub']==1); lb,ub=m['lb'],m['ub']; cl=[]; mem=collections.defaultdict(set); eq=[]; bal=[]; t0=time.time()
    def put(c,e):
        k=len(cl); cl.append(frozenset(c)); eq.append(e)
        for f in c: mem[f].add(k)
    for i in range(A.shape[0]):
        J=A.indices[A.indptr[i]:A.indptr[i+1]]; V=A.data[A.indptr[i]:A.indptr[i+1]]
        if len(J)<2: continue
        for sg,b in ((1,m['ru'][i]),(-1,-m['rl'][i])):
            if b>=INF: continue
            v=sg*V; mn=np.where(v>0,v*lb[J],v*ub[J]).sum()
            if not mn>-1e25: continue
            s=b-mn; k=B[J]&(2*np.abs(v)>s+1e-9)
            if k.sum()>1: put([2*int(x)+(a<0) for x,a in zip(J[k],v[k])], bool(k.all() and m['rl'][i]==m['ru'][i] and np.allclose(np.abs(v),s)))
        if B[J].all() and (np.abs(V)==abs(V[0])).all() and m['rl'][i]==m['ru'][i]==0: bal.append(([2*int(x) for x in J[V>0]],[2*int(x) for x in J[V<0]]))
    ch=True
    while ch and time.time()-t0<tl:
        ch=False; rest=[]
        for P,N in bal:
            cov=lambda Q: len(Q)==1 or bool(set.intersection(*[mem[f] for f in Q]))
            p,n=cov(P),cov(N)
            if p and n: continue
            if p or n: put(N if p else P,False); new.append(cl[-1]); ch=True
            else: rest.append((P,N))
        bal=rest
    return cl,eq,mem
def merge(m, C, only_nonbin=True):
    """戻り値: 新しい問題、統計。f は行から 0-1 の文字 1 つを除いた残り (only_nonbin なら 0-1 でない列だけ)"""
    cl,eq,mem=C; A=m['A'].tocsr(); B=m['I']&(m['lb']==0)&(m['ub']==1); lb,ub=m['lb'],m['ub']; G=collections.defaultdict(dict); act={}; pair=collections.defaultdict(dict)
    for i in range(A.shape[0]):
        n=A.indptr[i+1]-A.indptr[i]
        if n<2 or n>(40 if only_nonbin else 400): continue
        J=A.indices[A.indptr[i]:A.indptr[i+1]]; V=A.data[A.indptr[i]:A.indptr[i+1]]; b=np.where(B[J])[0]
        if only_nonbin:
            if len(b)!=1: continue
            xs=[b[0]]
        else:
            if len(b)!=n or not (np.abs(V)==abs(V[0])).all(): continue
            p=np.where(V>0)[0]; q=np.where(V<0)[0]
            if len(p)==1 and m['ru'][i]==0: xs=[p[0]]
            elif len(q)==1 and m['rl'][i]==0: xs=[q[0]]
            else: continue
        for k in xs:
            o=np.arange(n)!=k
            if not only_nonbin:   # x = 1 なら 0 と分かっている列 (x と同じクリーク) は式から除ける
                if n>400: continue
                o&=np.array([mem[2*int(J[k])].isdisjoint(mem[2*int(t)]) for t in J])
                if not o.any(): continue
            r=J[o]; v=V[o]
            s=v[0]
            key=tuple(zip(r.tolist(),np.round(v/s,10).tolist())); w=V[k]/s; L,U=m['rl'][i]/s,m['ru'][i]/s
            if s<0: L,U=U,L
            if key not in act:
                f=v/s; act[key]=(np.where(f>0,f*lb[r],f*ub[r]).sum(),np.where(f>0,f*ub[r],f*lb[r]).sum())
            x=2*int(J[k]); lo,up=act[key]
            # L <= f + w x <= U
            if L>-1e25 and np.isfinite(L) and abs(lo)<1e25:
                tight,loose,e=(L,L-w,x+1) if w>0 else (L-w,L,x)
                if loose<=lo+1e-7 and tight>lo+1e-7: G[key,0].setdefault(e,[]).append((tight,i))
            if U<1e25 and np.isfinite(U) and abs(up)<1e25:
                tight,loose,e=(U,U-w,x+1) if w<0 else (U-w,U,x)
                if loose>=up-1e-7 and tight<up-1e-7: G[key,1].setdefault(e,[]).append((tight,i))
            if only_nonbin and len(r)==2: pair[tuple(r.tolist())][x,round(float(v[1]/v[0]),9)]=i
    merge.G=G
    R=[];Cc=[];V=[];rl=[];ru=[];k=0; used=collections.Counter(); ng=0; big=0
    for (key,d),L in G.items():
        if len(L)<2: continue
        base=act[key][d]; rest=dict(L); cnt=collections.Counter(c for f in rest for c in mem.get(f,())); cand=[c for c,q in cnt.most_common(200) if q>1]
        while cand:
            c=max(cand,key=lambda c:sum(f in rest for f in cl[c])); S=[f for f in cl[c] if f in rest]
            if len(S)<2: break
            a={f:(max if d==0 else min)(t for t,_ in rest[f]) for f in S}
            b0=base
            if eq[c] and len(S)==len(cl[c]): b0=(min if d==0 else max)(a.values())
            const=b0   # f >= b0 + Σ (a-b0) lit
            for j,v in key: R.append(k);Cc.append(j);V.append(v)
            for f in S:
                q=a[f]-b0
                if q:
                    if f&1: const+=q; R.append(k);Cc.append(f>>1);V.append(q)
                    else: R.append(k);Cc.append(f>>1);V.append(-q)
                for _,i in rest.pop(f): used[i]+=1
            rl.append(const if d==0 else -INF); ru.append(INF if d==0 else const); k+=1; ng+=1; big=max(big,len(S)); cand=[q for q in cand if q!=c]
    # 行の両側 (範囲) は片側しか吸収されていないことがある: 片側の行か、両側とも使われたものだけ捨てる
    keep=np.ones(A.shape[0],bool)
    for i,c in used.items():
        sides=(m['rl'][i]>-INF)+(m['ru'][i]<INF)
        if c>=sides: keep[i]=False
    q=dict(m); M=sp.csr_matrix((V,(R,Cc)),shape=(k,A.shape[1])); M.sum_duplicates(); q['A']=sp.vstack([A[keep],M]).tocsc(); q['rl']=np.r_[m['rl'][keep],rl]; q['ru']=np.r_[m['ru'][keep],ru]; q['rn']=[x for x,w in zip(m['rn'],keep) if w]+[f'G{i}' for i in range(k)]
    prod=[(len(v)) for p,v in pair.items() if len(v)>=3 and len({a for _,a in v})>=3]
    return q,dict(rows=ng,gone=int((~keep).sum()),used=len(used),big=big,prod=len(prod),prodrows=int(sum(prod)))
def swap(m, C, depth=3, cap=4000, tl=20):
    """クリーク K の中の組 N を、つり合いの行 Σ_P x = Σ_N x (または Σ_P <= Σ_N) の反対側 P と入れ替える (K∖N ∪ P もクリーク)。重ならない N をできるだけ多く一度に入れ替える。
    1 つの K に、側の向きの違う組がいくつかあれば分けて作る。新しいものだけを C に足し、足したものの一覧を返す"""
    cl,eq,mem=C; A=m['A'].tocsr(); B=m['I']&(m['lb']==0)&(m['ub']==1); t0=time.time(); S=[]; by=collections.defaultdict(list)
    for i in range(A.shape[0]):
        J=A.indices[A.indptr[i]:A.indptr[i+1]]; V=A.data[A.indptr[i]:A.indptr[i+1]]
        if not 2<=len(J)<=2000 or not B[J].all() or not (np.abs(V)==abs(V[0])).all(): continue
        P=[2*int(x) for x in J[V>0]]; N=[2*int(x) for x in J[V<0]]
        if not P or not N: continue
        for a,b,ok in ((P,N,m['ru'][i]==0),(N,P,m['rl'][i]==0)):   # Σ_a <= Σ_b
            if ok: k=len(S); S.append((a,b)); [by[x].append(k) for x in b]
    out=[]; todo=list(range(len(cl)))
    for d in range(depth):
        nx=[]
        for c in todo:
            if time.time()-t0>tl or len(out)>=cap: break
            K=cl[c]; cnt=collections.Counter(k for x in K for k in by.get(x,())); full=[k for k,q in cnt.items() if q==len(S[k][1]) and not K.issuperset(S[k][0])]
            full.sort(key=lambda k:(-len(S[k][0]),k)); fam=0
            while full and fam<4:
                fam+=1; used=set(); take=[]; rest=[]
                for k in full:
                    (rest if used.intersection(S[k][1]) else take).append(k)
                    if take and take[-1]==k: used.update(S[k][1])
                Q=set(K)-used
                for k in take: Q.update(S[k][0])
                full=rest
                if any(f^1 in Q for f in Q): continue
                L=sorted(Q,key=lambda f:len(mem.get(f,())))
                if len(Q)<3 or set.intersection(*[mem.get(f,set()) for f in L]): continue
                k=len(cl); cl.append(frozenset(Q)); eq.append(False); [mem[f].add(k) for f in Q]; out.append(cl[-1]); nx.append(k)
        todo=nx
    return out
def thresh(m, C, G, tl=20, cap=5000):
    """しきい値の行 (x = 1 なら f >= a の組と、y = 1 なら f <= b の組が同じ f に付くとき)。merge(only_nonbin=True) の後の merge.G を渡す。
    eq: つり合いの行 Σ_P = Σ_N (Σ_P <= Σ_N) があり P がクリークなら Σ_{P, a>=θ} x <= Σ_{N, b>=θ or 上限なし} y。cl: 無ければ Σ_{a>θ} x + Σ_{b<=θ} y <= 1 (どちらもクリークの中)。返すのは行を足した問題"""
    cl,eq,mem=C; A=m['A'].tocsr(); B=m['I']&(m['lb']==0)&(m['ub']==1); t0=time.time(); S=[]; by=collections.defaultdict(list); R=[]; ne=nc=0
    for i in range(A.shape[0]):
        J=A.indices[A.indptr[i]:A.indptr[i+1]]; V=A.data[A.indptr[i]:A.indptr[i+1]]
        if not 2<=len(J)<=2000 or not B[J].all() or not (np.abs(V)==abs(V[0])).all(): continue
        P=[2*int(x) for x in J[V>0]]; N=[2*int(x) for x in J[V<0]]
        for a,b,ok in ((P,N,m['ru'][i]==0),(N,P,m['rl'][i]==0)):
            if ok and a and b: [by[x].append(len(S)) for x in a]; S.append((a,b))
    keys=[k for k,d in G if d==0 and (k,1) in G]
    for key in keys:
        if time.time()-t0>tl or len(R)>=cap: break
        lo={f:max(t for t,_ in v) for f,v in G[key,0].items()}; up={f:min(t for t,_ in v) for f,v in G[key,1].items()}; mx=max(lo.values()); mn=min(up.values())
        if mx<=mn+1e-7: continue
        cand=collections.Counter(k for f in lo for k in by.get(f,())); done=False; best=None
        for k,_ in cand.most_common(8):
            P,N=S[k]; Y=[x for x in P if x in lo]; w=sum(x in up for x in N)
            if len(Y)>=1 and w and (len(P)==1 or set.intersection(*[mem.get(x,set()) for x in P])) and (best is None or len(Y)+w>best[0]): best=(len(Y)+w,k)
        if best:
            P,N=S[best[1]]; last=None
            for th in sorted({lo[x] for x in P if x in lo}):
                X=frozenset(x for x in N if up.get(x,INF)>=th-1e-7)
                if len(X)==len(N) or X==last: continue
                last=X; R.append(({x:1. for x in P if lo.get(x,-INF)>=th-1e-9},X,0.)); ne+=1; done=True
        if not done:
            c=lambda D: max(((sum(x in D for x in cl[k]),k) for k in {k for x in D for k in mem.get(x,())}),default=None)
            a,b=c(lo),c(up)
            if not a or not b: continue
            a=[x for x in cl[a[1]] if x in lo]; b=[x for x in cl[b[1]] if x in up]; last=None
            for th in sorted({lo[x] for x in a}):
                X=frozenset(x for x in b if up[x]<th-1e-7)
                if not X or X==last: continue
                last=X; Y=[x for x in a if lo[x]>=th-1e-9]
                if set(Y)&X or any(x^1 in X for x in Y) or set.intersection(*[mem.get(x,set()) for x in list(Y)+list(X)]): continue
                R.append(({**{x:1. for x in Y},**{x:1. for x in X}},(),1.)); nc+=1
    M=[];J=[];V=[];ru=[]
    for k,(Y,X,b) in enumerate(R):
        for x,v in list(Y.items())+[(x,-1.) for x in X]:
            M.append(k); J.append(x>>1); V.append(-v if x&1 else v); b-=v if x&1 else 0
        ru.append(b)
    q=dict(m); k=len(R)
    if k: q['A']=sp.vstack([m['A'].tocsr(),sp.csr_matrix((V,(M,J)),shape=(k,len(m['c'])))]).tocsc(); q['rl']=np.r_[m['rl'],np.full(k,-INF)]; q['ru']=np.r_[m['ru'],ru]; q['rn']=list(m['rn'])+[f'H{i}' for i in range(k)]
    return q,dict(keys=len(keys),eq=ne,cl=nc,rows=k,gone=0)
def xfer(m,new):
    """つり合いの行ごしに写した新しいクリーク (長さ 3 以上) を行として足す"""
    L=[sorted(c) for c in new if len(c)>2]; q=dict(m); k=len(L)
    if k:   # 文字 2j+1 = 1-x は係数 -1、右辺を 1 減らす
        R=[i for i,c in enumerate(L) for _ in c]; J=[f>>1 for c in L for f in c]; V=[-1. if f&1 else 1. for c in L for f in c]
        q['A']=sp.vstack([m['A'].tocsr(),sp.csr_matrix((V,(R,J)),shape=(k,len(m['c'])))]).tocsc(); q['rl']=np.r_[m['rl'],np.full(k,-INF)]; q['ru']=np.r_[m['ru'],[1.-sum(f&1 for f in c) for c in L]]; q['rn']=list(m['rn'])+[f'X{i}' for i in range(k)]
    return q,dict(new=len(new),new3=k,gone=0,rows=k,big=max(map(len,L),default=0))
def nodes(m, C, lpsafe=False):
    """「1 の数が 0 か 2」の点 → 入る和 = 出る和"""
    cl,eq,mem=C; A=m['A'].tocsr(); B=m['I']&(m['lb']==0)&(m['ub']==1); n=A.shape[1]; cf=lambda a,b: not mem[2*a].isdisjoint(mem[2*b]); two=[]; imp=collections.defaultdict(list); W=[]
    for i in range(A.shape[0]):
        J=A.indices[A.indptr[i]:A.indptr[i+1]]; V=A.data[A.indptr[i]:A.indptr[i+1]]
        if len(J)<2 or len(J)>400 or not B[J].all() or not (np.abs(V)==abs(V[0])).all(): continue
        u=V/abs(V[0]); lo,hi=m['rl'][i]/abs(V[0]),m['ru'][i]/abs(V[0])
        if (u==1).all() and hi==2 and lo<=0: two.append((i,J.tolist()))
        for sg,b in ((1,hi),(-1,-lo)):
            if b==0:
                K=J[u*sg>0].tolist(); T=J[u*sg<0].tolist(); W.append((i,sg,K,T))
                for x in K: imp[x].append(T)
    E=[];Ss=[];dead=set();good=0;miss=0;byc=collections.defaultdict(list)
    for i,L in two:
        col={};comps=[];ok=True
        for r in L:
            if r in col: continue
            col[r]=0;st=[r];cc=[r]
            while st and ok:
                a=st.pop()
                for b in L:
                    if b!=a and not cf(a,b):
                        if b not in col: col[b]=1-col[a];st.append(b);cc.append(b)
                        elif col[b]==col[a]: ok=False;break
            comps.append(cc)
            if not ok: break
        if not ok: continue
        sd={x:(k,col[x]) for k,cc in enumerate(comps) for x in cc}
        if not all(any(all(cf(x,t) or sd.get(t)==(sd[x][0],1-sd[x][1]) for t in T) for T in imp.get(x,())) for x in L): continue
        good+=1;dead.add(i);k=len(Ss);Ss.append(set(L));E.append([([x for x in cc if col[x]==0],[x for x in cc if col[x]==1]) for cc in comps])
        for x in L: byc[x].append(k)
    for i,sg,K,T in W:
        if (m['rl'][i]>-INF) and (m['ru'][i]<INF): continue
        # 捨ててよいのは、x in K と同時に 1 になれる相手 (点の中で衝突しない列) が全部 T に入っているときだけ
        if K and all(cf(a,b) for p,a in enumerate(K) for b in K[:p]) and any(Ss[k].issuperset(K) and Ss[k].issuperset(T) and all(y==x or y in T or cf(x,y) for x in K for y in Ss[k]) for k in byc.get(K[0],()) if not lpsafe or any((set(K)<=set(a) and set(b)<=set(T)) or (set(K)<=set(b) and set(a)<=set(T)) for a,b in E[k])): dead.add(i)
        elif K: miss+=1
    keep=np.array([i not in dead for i in range(A.shape[0])]); R=[];Cc=[];V=[];rl=[];ru=[];k=0
    for comps in E:
        for a,b in comps: R+=[k]*(len(a)+len(b));Cc+=a+b;V+=[1.]*len(a)+[-1.]*len(b);rl.append(0.);ru.append(0.);k+=1
        l=[x for a,_ in comps for x in a]; R+=[k]*len(l);Cc+=l;V+=[1.]*len(l);rl.append(-INF);ru.append(1.);k+=1
    M=sp.csr_matrix((V,(R,Cc)),shape=(k,n)); q=dict(m);q['A']=sp.vstack([A[keep],M]).tocsc();q['rl']=np.r_[m['rl'][keep],rl];q['ru']=np.r_[m['ru'][keep],ru];q['rn']=[x for x,w in zip(m['rn'],keep) if w]+[f'N{i}' for i in range(k)]
    return q,dict(two=len(two),good=good,gone=len(dead),new=k,miss=miss)
