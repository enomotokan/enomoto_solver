# 大 M の行 (0-1 1 本 + 整数/連続 1 本) を、等式・不等式クリークの行ごとにまとめる
from lib import *; import pickle,time
def merge(m,verbose=1):
    A=m['A'].tocsr(); n=A.shape[1]; B=m['I']&(m['lb']==0)&(m['ub']==1); lo={} ; up={} ; drop=np.zeros(A.shape[0],bool)
    for i in range(A.shape[0]):
        if A.indptr[i+1]-A.indptr[i]!=2: continue
        j=A.indices[A.indptr[i]:A.indptr[i+1]]; v=A.data[A.indptr[i]:A.indptr[i+1]]
        if B[j[0]]==B[j[1]]: continue
        k=0 if B[j[0]] else 1; x,z=j[k],j[1-k]; a,c=v[k]/v[1-k],v[1-k]
        L,U=m['rl'][i]/c,m['ru'][i]/c
        if c<0: L,U=U,L   # L <= z + a x <= U
        ok=True
        if L>-INF: lo.setdefault(z,{}); lo[z][x]=max(lo[z].get(x,-INF),L-a); ok&=L<=m['lb'][z]+1e-9
        if U<INF: up.setdefault(z,{}); up[z][x]=min(up[z].get(x,INF),U-a); ok&=U>=m['ub'][z]-1e-9
        if ok: drop[i]=True
    # クリーク
    cl=[]
    for i in range(A.shape[0]):
        s,e=A.indptr[i:i+2]
        if e-s>=3 and (A.data[s:e]==1).all() and B[A.indices[s:e]].all() and m['ru'][i]==1: cl.append((A.indices[s:e],m['rl'][i]==1))
    return lo,up,drop,cl
m=pickle.load(open('doon_h.pkl','rb')); lo,up,drop,cl=merge(m); print(drop.sum(),len(cl),'eq',sum(e for _,e in cl))
A=m['A'].tocsr(); C=m['A'].tocsc(); z=sorted(lo)[:1]+sorted(lo)[40:41]
col2=collections.defaultdict(list)
for k,(c,_) in enumerate(cl):
    for j in c: col2[j].append(k)
for q in z:
    print(m['cn'][q],m['lb'][q],m['ub'][q],'lo',len(lo[q]),'up',len(up[q]))
    for nm,D in (('lo',lo[q]),('up',up[q])):
        print(nm, sorted(collections.Counter(D.values()).items())[:30])
        cnt=collections.Counter(k for x in D for k in col2[x]); print('  クリークへの入り',[(k,c,len(cl[k][0]),cl[k][1]) for k,c in cnt.most_common(4)])
        # 共通の行
        r=collections.Counter(i for x in D for i in C.indices[C.indptr[x]:C.indptr[x+1]]); print('  行',[(c,A[i].nnz,m['rn'][i]) for i,c in r.most_common(5)])
