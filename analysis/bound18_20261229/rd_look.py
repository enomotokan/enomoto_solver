from mlib import *
import collections
a=arrays(load('rd-rplusc-21')); R=rows_of(a); sh=lambda i:' '.join(f"{x:+.6g}*{a['cn'][j]}{'b' if a['integ'][j] else ''}" for j,x in zip(*R[i]))+f"  [{a['rl'][i]:g},{a['ru'][i]:g}]"
for j in np.where(a['c']!=0)[0]: print(a['cn'][j],a['c'][j],a['lb'][j],a['ub'][j],[sh(i) for i in range(a['m']) if j in R[i][0]][:5])
eq=[i for i in range(a['m']) if a['rl'][i]==a['ru'][i]]; print(len(eq));
for i in eq[:60:2]: print('  ',sh(i)[:260])
fam=collections.defaultdict(list)
for i in range(a['m']):
    if len(R[i][0])>=5 and a['rl'][i]!=a['ru'][i]: fam[tuple(sorted(j for j in R[i][0] if a['integ'][j]))].append(i)
print('大 M の行の 0-1 の組',len(fam),sorted(len(v) for v in fam.values())[-10:])
k=max(fam,key=lambda q:len(fam[q])); print([a['cn'][j] for j in k]);
for i in fam[k][:8]: print('  ',sh(i))
bb=collections.Counter(tuple(a['cn'][j] for j in R[i][0] if not a['integ'][j]) for i in fam[k]); print(bb.most_common(6))
