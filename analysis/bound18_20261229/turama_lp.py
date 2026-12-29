"""turama: LP の解の台を、同一視した列と組 (0 か 2) のグラフで見る。"""
from mlib import *
import collections
h=load('neos-3555904-turama'); a=arrays(h); R=rows_of(a); g=highspy.Highs(); g.setOptionValue('output_flag',False); lp=h.getLp(); lp.integrality_=[]; g.passModel(lp); g.run(); x=np.array(g.getSolution().col_value); print(g.getInfo().objective_function_value)
G=[R[i][0].tolist() for i in range(a['m']) if a['ru'][i]==2 and (R[i][1]>0).all()]
par=list(range(a['n']))
def f(q):
    while par[q]!=q: q=par[q]
    return q
for s in G:
    if len(s)==2: par[f(s[0])]=f(s[1])
P=[R[i][0].tolist() for i in range(a['m']) if a['ru'][i]==1 and len(R[i][0])>50]
lab=collections.defaultdict(list)
for k,s in enumerate(P):
    for j in s: lab[f(j)].append(k)
S=sorted({f(j) for j in range(a['n']) if x[j]>1e-6}); cc=collections.defaultdict(float)
for j in range(a['n']): cc[f(j)]+=a['c'][j]
print('台',len(S),collections.Counter(round(float(x[j]),3) for j in S).most_common(8)); obj=[j for j in S if cc[j]!=0]; print('目的ありの台',len(obj));
print(sorted(((round(float(x[j]),3),round(float(cc[j]),1),sorted(set(lab[j]))) for j in obj),key=lambda q:q[2])[:60])
print('長い詰めの行 (行名, 列数, LP の和)',[(k,len(s),round(float(x[s].sum()),2)) for k,s in enumerate(P)])
gs=collections.Counter()
for s in {frozenset(f(j) for j in s) for s in G if len(s)>2}:
    v=sum(x[j] for j in s)
    if v>1e-6: gs[(round(float(v),2),sum(1 for j in s if x[j]>1e-6))]+=1
print('正の組 (和, 台の数)',gs.most_common(15))
