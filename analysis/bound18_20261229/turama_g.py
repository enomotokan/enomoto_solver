"""turama の構造: 「1 の数は 0 か 2」の組と、集合詰めの長い行を数える。"""
from mlib import *
import collections
a=arrays(load('neos-3555904-turama')); R=rows_of(a)
G=[set(R[i][0].tolist()) for i in range(a['m']) if a['ru'][i]==2 and (R[i][1]>0).all()]
par=list(range(a['n']))
def f(x):
    while par[x]!=x: par[x]=par[par[x]]; x=par[x]
    return x
for g in G:
    if len(g)==2: x,y=g; par[f(x)]=f(y)
N=set(frozenset(f(j) for j in g) for g in G if len(g)>2)
zero=[j for j in range(a['n'])]
PS=collections.Counter(frozenset(f(j) for j in R[i][0]) for i in range(a['m']) if a['ru'][i]==1 and len(R[i][0])>2)
print('組',len(N),'集合詰め (3 列以上)',len(PS),sorted(len(s) for s in PS)[-12:],'小さいもの',collections.Counter(len(s) for s in PS).most_common(8))
rep={f(j) for j in range(a['n'])}; deg=collections.Counter(j for g in N for j in g); lng=[s for s in PS if len(s)>50]; ld=collections.Counter(j for s in lng for j in s)
print('列',len(rep),'組に入る数',sorted(collections.Counter(deg.get(j,0) for j in rep).items())); print('長い詰めに入る数',sorted(collections.Counter(ld.get(j,0) for j in rep).items()))
cc=collections.defaultdict(float)
for j in range(a['n']): cc[f(j)]+=a['c'][j]
print('目的のある代表',sum(1 for j in rep if cc[j]!=0), '目的ありの組の数',sorted(collections.Counter((deg.get(j,0),cc[j]!=0,ld.get(j,0)) for j in rep).items())[:24])
mix=collections.Counter((len(g),sum(cc[j]!=0 for j in g)) for g in N); print('組 (大きさ, 目的ありの列)',mix.most_common(12))
