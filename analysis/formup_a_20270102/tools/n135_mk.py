"""neos-1354092: 固定の後の問題で (1) 同じ属性の人の数 (2) 残りの A を 0 に置いた「下界に届くか」の問題を書き出す (3) 同じ属性の人を整数列にまとめた形"""
from lib import *; import os
W=os.environ['W']; m=read(f'{W}/w/n135_fix.mps'); N=m['cn']; A=m['A'].tocsr(); C=m['A'].tocsc(); free=[j for j,n in enumerate(N) if n[0]=='A' and m['lb'][j]<m['ub'][j]]; print('残りの A',len(free))
q=dict(m,ub=m['ub'].copy()); q['ub'][free]=0; write(q,f'{W}/w/n135_zero.mps'); h=hpre(q); print('0 に置いた後',stat(q),'HiGHS の前処理',stat(h))
P=collections.defaultdict(list); rows={i:m['rn'][i] for i in range(len(m['rn']))}
part={}
for i in range(A.shape[0]):
    J=A.indices[A.indptr[i]:A.indptr[i+1]]
    if m['rl'][i]==m['ru'][i]==1:
        for j in J: part[j]=i
for j,n in enumerate(N):
    if n[0]=='X': P[tuple((i,v) for i,v in zip(C.indices[C.indptr[j]:C.indptr[j+1]],C.data[C.indptr[j]:C.indptr[j+1]]) if i!=part[j])].append(j)
print('X',sum(map(len,P.values())),'違う列の型',len(P),'人の型',len(P)/7,collections.Counter(len(v) for v in P.values()).most_common(8))
