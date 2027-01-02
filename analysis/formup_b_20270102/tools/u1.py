"""uct: 小さい行の束で破れた式を読む"""
import sys; sys.argv=['rowblk.py']
import rowblk as r
from lib import *
p='uct-subprob'; m=read(f'../mps/{p}.mps.gz'); k,xs=r.best(p,m); v,x,pi=r.lpx(m); A=m['A'].tocsr(); C=m['A']; G=r.G; G.update(A=C,c=m['c'],lb=m['lb'],ub=m['ub'],rl=m['rl'],ru=m['ru'],I=m['I'],pi=pi,x=x)
print('費用',collections.Counter((re.sub(r'\d+','#',n),c) for n,c in zip(m['cn'],m['c'])).most_common(8))
pat=lambda s:re.sub(r'\d+','#',s)
d=collections.defaultdict(float); e=collections.defaultdict(float)
for n,c,a,b in zip(m['cn'],m['c'],xs,x): d[pat(n)]+=c*a; e[pat(n)]+=c*b
print('費用の内訳 最適/LP',{k:(round(d[k],1),round(e[k],1)) for k in d if d[k] or e[k]})
seen=[]
for NR in (8,12,18):
    for s in np.flatnonzero(abs(pi)>1e-9):
        R,K=r.grow(int(s),A,C,x,abs(pi)>1e-9,NR,80); K,g,b,l,t=r.solve((R,K))
        if b>l+1e-3: seen.append((len(R),b-l,R,K,g,b,l))
    print(NR,'破れ',len(seen))
    if seen: break
for q in sorted(seen,key=lambda q:(q[0],-q[1]))[:2]:
    _,dv,R,K,g,b,l=q; print('束の行',[m['rn'][i] for i in R]); print('式',' '.join(f"{c:+g}{m['cn'][j]}" for j,c in zip(K,g) if c),'>=',b,'LP で',round(l,3)); 
    for i in R: print('   ',' '.join(f"{c:+g}{m['cn'][j]}({x[j]:.2g})" for j,c in zip(A.indices[A.indptr[i]:A.indptr[i+1]],A.data[A.indptr[i]:A.indptr[i+1]])),m['rl'][i],m['ru'][i])
