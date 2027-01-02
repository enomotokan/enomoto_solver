"""「1 の数が 0 か 2」の点を流れの等式に置き換える (一般形)。
組 S: Σ_S x <= 2 (係数 1、0-1 だけ)。含意 e -> OR(T) は Σ_K x <= Σ_T y の行 (右辺 0、係数 ±1) から。T から e と衝突するものを除く。
S の中の「衝突しない対」のグラフが 2 部で、各 e の含意の T が S の反対側 (同じ成分) に収まれば、成分ごとに Σ_左 = Σ_右。
左右は (2 部の側どうしが衝突するので) それぞれ高々 1。S の中だけの行は捨て、Σ_左全部 <= 1 を足す (左どうしは成分が違っても衝突する)。"""
from lib import *
def conf(m,extra=()):
    A=m['A'].tocsr(); B=m['I']&(m['lb']>=0)&(m['ub']<=1); adj=collections.defaultdict(set)
    for i in range(A.shape[0]):
        s,e=A.indptr[i:i+2]; k=A.data[s:e]!=0; j=A.indices[s:e][k]; v=A.data[s:e][k]
        if m['ru'][i]>=INF or not B[j].all() or len(j)<2: continue
        mn=v[v<0].sum(); r=m['ru'][i]-mn; c=[(a,x) for a,x in zip(j,v) if x>0]
        big=[a for a,x in c if 2*x>r+1e-9]
        if len(big)>1:
            for a in big: adj[a].update(big)
        for a,x in c:
            if 2*x<=r+1e-9:
                for b,y in c:
                    if b!=a and x+y>r+1e-9: adj[a].add(b); adj[b].add(a)
    for a,b in extra: adj[a].add(b); adj[b].add(a)
    return adj,B
def flow(m,extra=(),verbose=1):
    adj,B=conf(m,extra); A=m['A'].tocsr(); n=A.shape[1]; cl=collections.defaultdict(list); two=[]; inrow=[]
    for i in range(A.shape[0]):
        s,e=A.indptr[i:i+2]; k=A.data[s:e]!=0; j=A.indices[s:e][k]; v=A.data[s:e][k]
        if not len(j) or not B[j].all() or not (abs(v)==1).all(): continue
        lo,hi=m['rl'][i],m['ru'][i]
        if (v==1).all() and hi==2 and lo<=0: two.append((i,frozenset(j)))
        for sg,b in ((1,hi),(-1,-lo)):
            if b==0:
                K=j[v*sg>0]; T=j[v*sg<0]
                for x in K: cl[x].append((i,frozenset(t for t in T if t not in adj[x])))
    for S in list(cl):   # 長さ 2 の点 (x = y) は触らない
        pass
    E=[];dead=set();good=0;why=collections.Counter(); Sset=[]
    for i,S in two:
        L=sorted(S); col={}; ok=True; comps=[]
        for r in L:
            if r in col: continue
            col[r]=0; st=[r]; cc=[r]
            while st and ok:
                a=st.pop()
                for b in L:
                    if b!=a and b not in adj[a]:
                        if b not in col: col[b]=1-col[a]; st.append(b); cc.append(b)
                        elif col[b]==col[a]: ok=False; break
            comps.append(cc)
            if not ok: break
        if not ok: why['2部でない']+=1; continue
        sd={}
        for k,cc in enumerate(comps):
            for x in cc: sd[x]=(k,col[x])
        for x in L:
            if not any(all(t in sd and sd[t]==(sd[x][0],1-sd[x][1]) for t in T) for _,T in cl.get(x,())): ok=False; break
        if not ok: why['含意が足りない']+=1; continue
        good+=1; Sset.append(S); dead.add(i)
        for cc in comps: E.append(([x for x in cc if col[x]==0],[x for x in cc if col[x]==1]))
    # S の中だけの 0 右辺の行・右辺 2 の行を捨てる (点の等式と片側 <= 1 から出る)
    byc=collections.defaultdict(list)
    for k,S in enumerate(Sset):
        for x in S: byc[x].append(k)
    for i in range(A.shape[0]):
        s,e=A.indptr[i:i+2]; kk=A.data[s:e]!=0; j=A.indices[s:e][kk]; v=A.data[s:e][kk]
        if len(j) and (abs(v)==1).all() and m['rl'][i]==-INF and m['ru'][i]==0 and any(set(j)<=Sset[k] for k in byc.get(j[0],())):
            k=next(k for k in byc[j[0]] if set(j)<=Sset[k])
            P=j[v>0]
            if all(x in adj[y] for x in P for y in P if x!=y): dead.add(i)   # 左がクリークなら等式から出る
    keep=np.array([i not in dead for i in range(A.shape[0])]); R=[];C=[];V=[];k=0
    for a,b in E: R+=[k]*(len(a)+len(b)); C+=a+b; V+=[1.]*len(a)+[-1.]*len(b); k+=1
    M=sp.csr_matrix((V,(R,C)),shape=(k,n)); R=[];C=[];p=0
    for S in Sset: pass
    # 片側 <= 1: 点ごとに、成分の左を合わせたもの (左どうし・左右とも違う成分は衝突)
    pos=0; G=[]
    for S in Sset:
        q=0;left=[]
        while q<len(S): a,b=E[pos]; left+=a; q+=len(a)+len(b); pos+=1
        G.append(left)
    for a in G: R+=[p]*len(a); C+=a; p+=1
    P=sp.csr_matrix((np.ones(len(C)),(R,C)),shape=(p,n)); q=dict(m)
    q['A']=sp.vstack([A[keep],M,P]).tocsc(); q['rl']=np.r_[m['rl'][keep],np.zeros(k),np.full(p,-INF)]; q['ru']=np.r_[m['ru'][keep],np.zeros(k),np.ones(p)]
    q['rn']=[x for x,w in zip(m['rn'],keep) if w]+[f'F{i}' for i in range(k)]+[f'P{i}' for i in range(p)]
    if verbose: print('Σ<=2 の組',len(two),'置き換え',good,'等式',k,'捨てた行',len(dead),dict(why),stat(q),flush=True)
    return q,good,len(two)
