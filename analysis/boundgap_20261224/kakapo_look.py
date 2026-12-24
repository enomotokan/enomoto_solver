import highspy,numpy as np,sys
from collections import Counter,defaultdict
h=highspy.Highs(); h.setOptionValue("output_flag",False); h.readModel("/home/user/enomoto_solver/.miplib_cache/neos-5107597-kakapo.mps"); lp=h.getLp()
A=lp.a_matrix_; n=lp.num_col_; m=lp.num_row_; rows=defaultdict(list)
assert str(A.format_).endswith('kColwise')
for j in range(n):
    for k in range(A.start_[j],A.start_[j+1]): rows[A.index_[k]].append((j,A.value_[k]))
integ=[int(x) for x in lp.integrality_]
def sig(i):
    lo,hi=lp.row_lower_[i],lp.row_upper_[i]
    return (len(rows[i]),'E' if lo==hi else 'L' if hi<1e20 else 'G',sum(integ[j]==1 for j,_ in rows[i]))
C=Counter(sig(i) for i in range(m)); print(C.most_common(12))
seen=set()
for i in range(m):
    s=sig(i)
    if s not in seen and len(seen)<9: seen.add(s); print(i,s,[(lp.col_names_[j],v) for j,v in rows[i]][:6],lp.row_lower_[i],lp.row_upper_[i])
# 2つの 0-1 列だけの行
P=[tuple(sorted(j for j,_ in rows[i])) for i in range(m) if len(rows[i])==2 and all(integ[j] for j,_ in rows[i])]
print('0-1 列 2 本だけの行',len(P),'違う対',len(set(P)))
# 同じ連続列の対を持つ big-M 行
Q=defaultdict(list)
for i in range(m):
    c=tuple(sorted(j for j,_ in rows[i] if not integ[j])); b=[(j,v) for j,v in rows[i] if integ[j]]
    if len(c)==2 and len(b)==1: Q[c].append((i,b[0],lp.row_lower_[i],lp.row_upper_[i],[(lp.col_names_[j],v) for j,v in rows[i]]))
print('連続列の対',len(Q),Counter(len(v) for v in Q.values()))
for c in list(Q)[:2]:
    for x in Q[c]: print('  ',x[4],x[2],x[3])
