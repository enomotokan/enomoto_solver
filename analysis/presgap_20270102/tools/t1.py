from lib import *; import pickle,time
m,g=pickle.load(open('neos-3555904-turama.pkl','rb'))
def nodes(m):
    """Σ_S x <= 2 と x_e <= Σ_{S\\e} x (全部の e) の組 S (0 か 2 の点)"""
    A=m['A'].tocsr(); T=collections.defaultdict(set); two=set(); cl=[]
    for i in range(A.shape[0]):
        s,e=A.indptr[i:i+2]; j=A.indices[s:e]; v=A.data[s:e]
        k=v!=0; j=j[k]; v=v[k]
        if (v==1).all() and m['ru'][i]==2: two.add(frozenset(j))
        elif (v==1).all() and m['ru'][i]==1: cl.append(j)
        elif m['ru'][i]==0 and (v>0).sum()==1 and (abs(v)==1).all(): T[frozenset(j)].add(j[v>0][0])
    return [S for S in T if len(T[S])==len(S) and (S in two or len(S)==2)],T,two,cl
N,T,two,cl=nodes(m); print('0か2の点',len(N),collections.Counter(len(s) for s in N).most_common(12),'2の行だけ',len(two-set(N)),'x<=Σだけ',len(set(T)-set(N)),'クリーク',len(cl))
deg=collections.Counter(len(s) for s in N); cn=collections.Counter(x for S in N for x in S); print('列が入る点の数',collections.Counter(cn.values()), '列',len(m['c']))
adj=collections.defaultdict(set)
for c in cl:
    for a in c: adj[a].update(c)
def split(S):
    S=list(S); col={}; 
    # 衝突グラフの補グラフ (両立する対) が 2 部で、各側がクリーク ⇔ 補グラフが 2 部
    comp=0
    for r in S:
        if r in col: continue
        comp+=1; col[r]=0; st=[r]
        while st:
            a=st.pop()
            for b in S:
                if b!=a and b not in adj[a]:
                    if b not in col: col[b]=1-col[a]; st.append(b)
                    elif col[b]==col[a]: return None,comp
    return col,comp
R=collections.Counter(); 
for S in N: c,k=split(S); R[('2部' if c else '×', min(k,3), len(S) if len(S)<6 else 6)]+=1
print(R)
print('費用',collections.Counter(np.sign(m['c'])), (m['c']!=0).sum())
