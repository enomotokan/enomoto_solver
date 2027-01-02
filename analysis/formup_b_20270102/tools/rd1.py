import sys; sys.path.insert(0,'.')
from lib import *
import rowblk as rb
p='rd-rplusc-21'; m=read(f'../mps/{p}.mps.gz'); A=m['A'].tocsr(); cn=m['cn']; k,xs=rb.best(p,m); print('最適',k); B=m['I']
ln=np.diff(A.indptr); big=np.flatnonzero((ln==7)|(ln==8)|(ln==6)); row=lambda i:(A.indices[A.indptr[i]:A.indptr[i+1]],A.data[A.indptr[i]:A.indptr[i+1]])
T=collections.Counter(); first={}; lhs=collections.Counter()
for i in np.flatnonzero((A!=0).sum(1).A1>=6 if hasattr((A!=0).sum(1),'A1') else ln>=6):
    j,v=row(i)
    if abs(v).max()<9e6: continue
    z=tuple(int(q) for q,w in zip(j,v) if abs(w)>=9e6); T[z]+=1; first.setdefault(z,i); lhs[tuple(cn[q] for q,w in zip(j,v) if abs(w)<9e6)]+=1
print('大M の組',len(T),'組ごとの行',collections.Counter(T.values()).most_common(5),'連続の列の型',len(lhs),lhs.most_common(4)); u=sorted({q for z in T for q in z}); print('0-1',len(u))
tight=[];
for z,i in list(first.items()):
    on=all(xs[q]>.5 for q in z)
    if on: tight.append(z)
print('最適解で全部 1 の組',len(tight));
for z in tight[:4]: j,v=row(first[z]); print(' '.join(f"{w:+g}{cn[q]}[{m['lb'][q]:g},{m['ub'][q]:g}]={xs[q]:.4g}" for q,w in zip(j,v)),'>=',m['rl'][first[z]])
C=m['A'].tocsc();
for q in u[:2]:
    print('列',cn[q],'行の数',C.indptr[q+1]-C.indptr[q]); s=0
    for i in C.indices[C.indptr[q]:C.indptr[q+1]]:
        if ln[i] and abs(row(i)[1]).max()<9e6 and s<6: s+=1; j,v=row(i); print('   ',' '.join(f"{w:+g}{cn[a]}" for a,w in zip(j,v))[:160],m['rl'][i],m['ru'][i])
print('x1,x2',xs[:2],'費用',m['c'][:3])
