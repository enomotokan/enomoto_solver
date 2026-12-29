"""n3div36: 根の LP と、最適値を打ち切り値にした被約費用の固定で残る列、同じ GUB の中の支配、容量の行の係数。"""
from mlib import *
import collections, itertools
h=load('n3div36'); a=arrays(h); R=rows_of(a)
g=highspy.Highs(); g.setOptionValue('output_flag',False); lp=h.getLp(); lp.integrality_=[]; g.passModel(lp); g.run(); z=g.getInfo().objective_function_value; s=g.getSolution(); d=np.array(s.col_dual); x=np.array(s.col_value)
print('LP',z,'小数の列',((x>1e-6)&(x<1-1e-6)).sum(),'正の列',(x>1e-6).sum())
for cut in (130800,130600,131000): print('打ち切り',cut,'残る列',(z+d<=cut-200+1e-6).sum(), '1 に固定',(z-d>cut-200).sum())
cap=[i for i in range(a['m']) if a['rl'][i]>0]; gub=[i for i in range(a['m']) if a['ru'][i]==1]
print('容量の行',len(cap),collections.Counter(tuple(sorted(set(R[i][1].tolist())))+(a['rl'][i],) for i in cap).most_common(14))
A=[{} for _ in range(a['n'])]
for i in cap:
    for j,v in zip(*R[i]): A[j][i]=min(v,a['rl'][i])
G=collections.defaultdict(list)
for i in gub:
    for j in R[i][0].tolist(): G[i].append(j)
c=a['c']; dom=set()
for i,J in G.items():
    for j in J:
        for k in J:
            if k!=j and k not in dom and c[k]<=c[j] and all(A[k].get(r,0)>=v for r,v in A[j].items()): dom.add(j); break
print('同じ GUB の中の支配 (右辺で頭打ち)',len(dom),'GUB の大きさ',collections.Counter(len(J) for J in G.values()))
# GUB をまたぐ列の重なり: 同じ行の台の列の組
sup=collections.Counter(frozenset(A[j]) for j in range(a['n'])); print('台の種類',len(sup),'台の大きさ',sorted(collections.Counter(len(A[j]) for j in range(a['n'])).items()))
print('例',[(a['cn'][j],c[j],A[j]) for j in G[gub[0]]])
nc=[A[j] for j in range(a['n'])]; key=collections.defaultdict(list)
for j in range(a['n']): key[tuple(sorted(A[j].items()))].append(j)
print('同じ係数の列の組',len(key),'最大',max(len(v) for v in key.values()))
