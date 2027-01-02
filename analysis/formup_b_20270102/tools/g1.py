import sys; sys.path.insert(0,'.')
from lib import *
import gzip,itertools
p='graphdraw-domain'; m=read(f'../mps/{p}.mps.gz'); A=m['A'].tocsr(); n=len(m['c']); mode=sys.argv[1]; cn=m['cn']; I=m['I']
d={nm:j for j,nm in enumerate(cn)}; x=np.zeros(n)
for l in gzip.open(f'../sol/{p}.1.sol.gz','rt'):
    t=l.split()
    if len(t)>=2 and t[0] in d: x[d[t[0]]]=float(t[1])
v,st,y,_,_=lp(m); c=m['c']
print('最適',c@x,'LP',v)
if mode=='o':
    for j in range(n):
        if c[j]: print(cn[j],'c',round(c[j],3),'範囲',m['lb'][j],m['ub'][j],'最適',x[j],'LP',round(y[j],3))
Bn=I&(m['ub']==1)
R=[(A.indices[A.indptr[i]:A.indptr[i+1]],A.data[A.indptr[i]:A.indptr[i+1]]) for i in range(A.shape[0])]
ge=[]  # 全行を Σ a x >= b に
for i,(j,w) in enumerate(R):
    if m['rl'][i]>-INF: ge.append((dict(zip(map(int,j),w)),m['rl'][i]))
    if m['ru'][i]<INF: ge.append((dict(zip(map(int,j),-w)),-m['ru'][i]))
# 上から / 下から x を連続列 d で抑える行: d + s x >= b
up=collections.defaultdict(list); lo=collections.defaultdict(list)
for a,b in ge:
    if len(a)==2:
        q=[j for j in a if not I[j]]; o=[j for j in a if I[j] and not Bn[j]]
        if len(q)==1 and len(o)==1 and a[q[0]]==1: (up if a[o[0]]==-1 else lo)[o[0]].append((q[0],b))   # x <= d-b / x >= b-d
big=[]
for a,b in ge:
    z=[j for j in a if Bn[j]]; o=[j for j in a if not Bn[j]]
    if len(z)==1 and len(o)==2 and a[z[0]]<0 and sorted(a[j] for j in o)==[-1,1]:
        P=[j for j in o if a[j]==1][0]; N=[j for j in o if a[j]==-1][0]; big.append((P,N,z[0],b-a[z[0]]))   # z=1 なら P-N >= s
print('大M',len(big)); S=collections.defaultdict(dict)
for P,N,z,s in big:
    for q,b in up[P]:
        for r,e in lo[N]: S[min(q,r),max(q,r)][z]=max(S[min(q,r),max(q,r)].get(z,0),s+b+e)     # P<=q-b, N>=e-r → q+r >= s+b+e
gub=[frozenset(map(int,j)) for i,(j,w) in enumerate(R) if m['rl'][i]==m['ru'][i]==1 and (w==1).all()]
rows=[];l=[]
for (q,r),Z in S.items():
    for G in gub:
        zz={z:-s for z,s in Z.items() if z in G and s>0}
        if zz: rows.append({q:1.,r:1.,**zz} if q!=r else {q:2.,**zz}); l.append(0.)
print('組の行',len(rows),'例',' '.join(f"{b:+g}{cn[a]}" for a,b in rows[0].items()),'>= 0')
def build(rows,l):
    E=sp.lil_matrix((len(rows),n))
    for k,dd in enumerate(rows):
        for a,b in dd.items(): E[k,a]=b
    q=dict(m); q['A']=sp.vstack([A,E]).tocsc(); q['rl']=np.r_[m['rl'],l]; q['ru']=np.r_[m['ru'],[INF]*len(l)]; q['rn']=m['rn']+[f'N{k}' for k in range(len(l))]; return q
q=build(rows,l); ax=q['A']@x; print('違反',(q['rl']-ax).max()); v2,st,y2,_,_=lp(q); print('足した LP',v2,'隙間の閉じ %.1f%%'%(100*(v2-v)/(c@x-v)))
write(q,f'{p}.pair.mps')
