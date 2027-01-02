# 304 本が必ず 0 の証明: 双対を小さい分数に丸め、有理数で Σ_Z x <= 0 を確かめる
from lib import *; import pickle,json
from fractions import Fraction as F
h=pickle.load(open('doon_h.pkl','rb')); Z=json.load(open('sh.json')); q=dict(h); q['c']=np.zeros(len(h['c'])); q['c'][Z]=-1.; q['off']=0.
r=lp(q); y=[F(float(v)).limit_denominator(1000) for v in r[4]]; A=h['A'].tocsc(); print('LP 最小 -Σ',r[0],'双対の値',collections.Counter(map(str,y)).most_common(6))
b=F(0); ok=True
for i,v in enumerate(y):
    if v: e=h['rl'][i] if v>0 else h['ru'][i]; ok&=abs(e)<1e29; b+=v*F(float(e))
# 下限 = y b + Σ min(d_j x_j)
mn=b
for j in range(A.shape[1]):
    d=F(float(q['c'][j]))-sum(y[i]*F(float(v)) for i,v in zip(A.indices[A.indptr[j]:A.indptr[j+1]],A.data[A.indptr[j]:A.indptr[j+1]]) if y[i])
    if d: e=h['lb'][j] if d>0 else h['ub'][j]; ok&=abs(e)<1e29; mn+=d*F(float(e))
print('有理数での下限',mn,ok,'使う行',sum(v!=0 for v in y))
