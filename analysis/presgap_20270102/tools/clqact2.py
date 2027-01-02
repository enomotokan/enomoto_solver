"""クリークの行で覆う版: 行 i の余分の判定・係数の締めに、i 以外の生きているクリーク行だけを使う (循環しない)。文字 2j = x、2j+1 = 1-x。"""
from lib import *
def run(m,cliques=(),tighten=True,verbose=1):
    """cliques: 行に無いクリーク (仮定の伝播など) の文字の組。使ったら行として足す。"""
    A=m['A'].tocsr().copy(); A.sort_indices(); R=A.shape[0]; B=m['I']&(m['lb']==0)&(m['ub']==1); rl=m['rl'].copy(); ru=m['ru'].copy(); lb,ub=m['lb'],m['ub']
    cl={}; by=collections.defaultdict(set)
    def reg(i):
        for k in (2*i,2*i+1):
            for e in cl.pop(k,()): by[e].discard(k)
        J=A.indices[A.indptr[i]:A.indptr[i+1]]; V=A.data[A.indptr[i]:A.indptr[i+1]]
        for q,(sg,b) in enumerate(((1,ru[i]),(-1,-rl[i]))):
            if b>=INF: continue
            v=sg*V; mn=np.where(v>0,v*lb[J],v*ub[J]).sum()
            if mn<=-1e25: continue
            s=b-mn; c=frozenset((2*x if a>0 else 2*x+1) for x,a in zip(J,v) if B[x] and 2*abs(a)>s+1e-9)
            if len(c)>1:
                cl[2*i+q]=c
                for e in c: by[e].add(2*i+q)
    for i in range(R): reg(i)
    for k,c in enumerate(cliques): cl[-k-1]=frozenset(c); [by[e].add(-k-1) for e in c]
    alive=np.ones(R,bool); nd=nt=0; used=set()
    order=sorted(range(R),key=lambda i:-(A.indptr[i+1]-A.indptr[i]))
    for i in order:
        s,e=A.indptr[i:i+2]; J=A.indices[s:e]; V=A.data[s:e]; chg=False
        for sg in (1,-1):
            b=ru[i] if sg>0 else -rl[i]
            if b>=INF: continue
            one=(rl[i]==-INF) if sg>0 else (ru[i]==INF); base=0.; L={}
            for x,a in zip(J,sg*V):
                if B[x]:
                    if a>0: L[2*x]=a
                    elif a<0: L[2*x+1]=-a; base+=a
                elif a: base+=max(a*lb[x],a*ub[x])
            if not abs(base)<1e25: continue
            # 貪欲: 残りの重みの節約 (和 - 最大) が一番大きいクリークで覆う
            G=[]; rest=dict(L); cand=collections.Counter(k for f in rest for k in by[f] if k>>1!=i)
            cand=[k for k,c in cand.items() if c>1]
            while cand:
                best=None
                for k in cand:
                    w=[rest[f] for f in cl[k] if f in rest]
                    if len(w)>1:
                        g=sum(w)-max(w)
                        if best is None or g>best[0]+1e-12: best=(g,k)
                if not best: break
                k=best[1]; c=[f for f in cl[k] if f in rest]; G.append([k,sorted(((rest.pop(f),f) for f in c),reverse=True)]); cand=[q for q in cand if q!=k]
            G+=[[None,[(w,f)]] for f,w in rest.items()]
            mx=base+sum(g[1][0][0] for g in G)
            if mx<=b+1e-9:
                if sg>0: ru[i]=INF
                else: rl[i]=-INF
                used|={g[0] for g in G if g[0] is not None and g[0]<0}; chg=True; continue
            if not one or not tighten: continue
            pos={x:k for k,x in enumerate(J)}
            for g in G:
                while True:
                    w,f=g[1][0]; w2=g[1][1][0] if len(g[1])>1 else 0.; d=b-(mx-w+w2); d=min(d,w-w2)
                    if d<=1e-7 or w-d<=1e-9: break
                    k=pos[f>>1]
                    if f&1: V[k]+=sg*d; base+=d
                    else:
                        V[k]-=sg*d; b-=d
                        if sg>0: ru[i]=b
                        else: rl[i]=-b
                    # 同じクリークで同点の文字は一緒に下げないと最大が変わらない: 変わらなければ止める
                    g[1][0]=(w-d,f); g[1].sort(reverse=True); nt+=1; chg=True; new=base+sum(h[1][0][0] for h in G)
                    if g[0] is not None and g[0]<0: used.add(g[0])
                    if new>=mx-1e-9 and not f&1 and False: break
                    mx=new
        if chg:
            A.data[s:e]=V
            if rl[i]==-INF and ru[i]==INF: alive[i]=False; nd+=1
            reg(i)
    A2=A[alive]; u=[c for k,c in enumerate(cliques) if -k-1 in used]; r=[];c=[];v=[];bb=[]
    for k,q in enumerate(u):
        neg=0
        for f in q: r.append(k);c.append(f>>1);v.append(-1. if f&1 else 1.);neg+=f&1
        bb.append(1.-neg)
    M=sp.csr_matrix((v,(r,c)),shape=(len(u),A.shape[1])); q=dict(m); q['A']=sp.vstack([A2,M]).tocsc(); q['A'].eliminate_zeros(); q['rl']=np.r_[rl[alive],np.full(len(u),-INF)]; q['ru']=np.r_[ru[alive],bb]; q['rn']=[x for x,k in zip(m['rn'],alive) if k]+[f'K{k}' for k in range(len(u))]
    if verbose: print('余分な行',nd,'締めた係数',nt,'足したクリーク',len(u),stat(q),flush=True)
    return q
