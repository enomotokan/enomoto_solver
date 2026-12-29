from mlib import *
import collections
a=arrays(load('neos-5107597-kakapo')); R=rows_of(a)
C=[j for j in range(a['n']) if a['integ'][j]==0]
print([(a['cn'][j][-3:],float(a['lb'][j]),float(a['ub'][j]),float(a['c'][j])) for j in C if a['c'][j]!=0 or a['ub'][j]<1e20][:30])
for i,(c,v) in enumerate(R):
    if a['integ'][c].sum()==0: print(' '.join(f"{x:+g}*{a['cn'][j][-3:]}" for j,x in zip(c,v)),float(a['rl'][i]),float(a['ru'][i]) if a['ru'][i]<1e20 else 'inf', end=' ; ')
print()
pairs=collections.defaultdict(list)
for i,(c,v) in enumerate(R):
    b=[j for j in c if a['integ'][j]]; k=[a['cn'][j][-3:] for j in c if not a['integ'][j]]
    if b: pairs[frozenset(k)].append([(a['cn'][j],float(x)) for j,x in zip(c,v)]+[float(a['rl'][i])])
print(len(pairs),collections.Counter(len(x) for x in pairs.values()))
for k in list(pairs)[:3]: print(sorted(k),*pairs[k],sep='\n   ')
deg=collections.Counter(j for k in pairs for j in k); print(len(deg),sorted(deg.items())[:140])
