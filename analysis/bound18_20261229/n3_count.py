"""n3div36: 列の本数 N = Σx や、費用の組ごとの本数を固定した LP の値。"""
from mlib import *
import collections
h=load('n3div36'); a=arrays(h); n=a['n']; c=a['c']; U=np.array([int(s.rsplit('U',1)[1]) for s in a['cn']]); nl=np.array([0]*n)
R=rows_of(a)
for i,(q,v) in enumerate(R):
    if a['rl'][i]>0: nl[q]+=1
print(sorted(collections.Counter(((c-600*U*1).astype(int)).tolist()).items())[:12]); print('費用 (U, 行の数)',sorted({(int(U[j]),int(nl[j]),float(c[j])) for j in range(n)})[:20])
cap=[i for i in range(a['m']) if a['rl'][i]>0]
same=sum(1 for k in range(0,len(cap)-1) if a['rl'][cap[k]]==a['rl'][cap[k+1]] and np.array_equal(R[cap[k]][0],R[cap[k+1]][0]) and np.array_equal(R[cap[k]][1],R[cap[k+1]][1])); print('となりと同じ容量の行',same)
g=highspy.Highs(); g.setOptionValue('output_flag',False); lp=h.getLp(); lp.integrality_=[]; g.passModel(lp); g.run(); x=np.array(g.getSolution().col_value); print('LP',g.getInfo().objective_function_value,'N',x.sum(),{u:round(float(x[U==u].sum()),3) for u in sorted(set(U))}, 'ΣU',float((x*U).sum()))
g.addRow(0.0,1e9,n,np.arange(n,dtype=np.int32),np.ones(n)); r=g.getNumRow()-1
for k in range(4,14): g.changeRowBounds(r,float(k),float(k)); g.run(); print(k,g.modelStatusToString(g.getModelStatus()),round(g.getInfo().objective_function_value,1),end=' | ')
print()
