"""等式の行 (連続列だけ・下限 0) を、2 行に逆の符号で出る列でつないだ塊の形の数え: 線・木 (道が 1 通り)・輪あり、と、使えない訳: python3 tree_look.py 問題"""
from lib import *; import os,sys,json
W=os.environ['W']; p=sys.argv[1]; r=dict(p=p)
for nm in('元','前処理後'):
    m=read(f'{W}/all/{p}.mps.gz') if nm=='元' else hpre(m,time_limit=30.); A=m['A'].tocsr(); C=A.tocsc(); I,lb=m['I'],m['lb']
    if not A.shape[0]: break
    NI=np.asarray((A[:,np.where(I)[0]]!=0).sum(1)).ravel()>0; NL=np.asarray((A[:,np.where(lb!=0)[0]]!=0).sum(1)).ravel()>0; eq=(m['rl']==m['ru'])&(np.diff(A.indptr)>1); E=eq&~NI&~NL; ct=collections.Counter(等式=int(eq.sum()),整数あり=int((eq&NI).sum()),下限が0でない=int((eq&~NI&NL).sum()),使える=int(E.sum())); par={i:i for i in np.where(E)[0]}
    def f(a):
        while par[a]!=a: par[a]=par[par[a]]; a=par[a]
        return a
    L=[];bad=set()
    for j in np.where(~I)[0]:
        R=[(i,v) for i,v in zip(C.indices[C.indptr[j]:C.indptr[j+1]],C.data[C.indptr[j]:C.indptr[j+1]]) if E[i]]
        if len(R)>=2:
            for a,_ in R[1:]: par[f(a)]=f(R[0][0])
            if len(R)==2 and R[0][1]*R[1][1]<0: L.append((R[0][0],R[1][0]))
            else: bad.add(R[0][0])
    G=collections.defaultdict(list); [G[f(i)].append(i) for i in par]; D=collections.defaultdict(set); [D[f(a)].add((min(a,b),max(a,b))) for a,b in L]; B={f(a) for a in bad}
    for g,K in G.items():
        if len(K)<3: ct['小さい']+=1; continue
        if g in B: ct['流れでない列']+=1; continue
        deg=collections.Counter(x for e in D[g] for x in e); k='輪あり' if len(D[g])>=len(K) else '線' if max(deg.values())<=2 else '木'; d=m['rl'][K]; ct[k+('' if ((d>=0).all() or (d<=0).all()) and d.any() else ' 需要の符号が混じる/0')]+=1; ct[k+' 最大の行']=max(ct[k+' 最大の行'],len(K))
    r[nm]=dict(ct)
print(json.dumps(r,ensure_ascii=False),flush=True)
