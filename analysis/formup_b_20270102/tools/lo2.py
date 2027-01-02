import sys; sys.path.insert(0,'.')
from lib import *
import gzip,time
p='neos-3024952-loue'; m=read(f'../mps/{p}.mps.gz'); A=m['A'].tocsr(); n=len(m['c']); mode=sys.argv[1]
d={nm:j for j,nm in enumerate(m['cn'])}; x=np.zeros(n)
for l in gzip.open(f'../sol/{p}.1.sol.gz','rt'):
    t=l.split()
    if len(t)>=2 and t[0] in d: x[d[t[0]]]=float(t[1])
# 一般の形: 整数列 s を共有する等式の組。g = s 以外の係数のうち 1 でないものの最大公約数。同じ g の行を束ねる
B=collections.defaultdict(list)
for i in range(A.shape[0]):
    if m['rl'][i]!=m['ru'][i]: continue
    j=A.indices[A.indptr[i]:A.indptr[i+1]]; v=A.data[A.indptr[i]:A.indptr[i+1]]
    for s in j[j>=3150]: B[int(s)].append(i)
rows=[];lo=[];hi=[];nc=[];xn=list(x)
def add(d,l,u): rows.append(d); lo.append(l); hi.append(u)
# 行 i: Σ v_j x_j + s = b (v は −1, −10, −20 …と +)。Y = 単位の係数の項の和 (−の向き) は >=0 とは限らない: x_{t+1}-o_t >= 0 の対で >=0
G=10
for s,I in B.items():
    Y=[];D=[]
    for i in I:
        j=A.indices[A.indptr[i]:A.indptr[i+1]]; v=A.data[A.indptr[i]:A.indptr[i+1]]; un={int(a):-b for a,b in zip(j,v) if abs(b)==1 and a!=s}
        Y.append(un); D.append(int(-m['rl'][i]))
    R=[[(d0+k)%G for k in range(G)] for d0 in D]
    if 'a' in mode: 
        e={}
        for u in Y: e.update(u)
        mn=min(sum(r[k] for r in R) for k in range(G)); add(e,mn,INF)
    if 'h' in mode:
        q=n+len(nc); nc+=[('q',300.)]+[('r',1.)]*G; sv=int(round(x[s])); xn+=[sv//G]+[float(k==sv%G) for k in range(G)]
        add({q+1+k:1. for k in range(G)},1.,1.); add({s:-1.,q:float(G),**{q+1+k:float(k) for k in range(1,G)}},0.,0.)
        for u,r in zip(Y,R): add({**u,**{q+1+k:-float(r[k]) for k in range(G) if r[k]}},0.,INF)
if mode!='o': print('組',len(B),'行',len(next(iter(B.values()))),'D',D,'Σ の下限',min(sum(r[k] for r in R) for k in range(G)))
N=n+len(nc); E=sp.lil_matrix((len(rows),N))
for k,dd in enumerate(rows):
    for a,b in dd.items(): E[k,a]=b
AA=sp.vstack([sp.hstack([A,sp.csr_matrix((A.shape[0],N-n))]),E]).tocsc(); z=np.zeros(N-n); M=AA.shape[0]
q=dict(A=AA,c=np.r_[m['c'],z],lb=np.r_[m['lb'],z],ub=np.r_[m['ub'],[u for _,u in nc]],I=np.r_[m['I'],np.ones(N-n,bool)],rl=np.r_[m['rl'],lo],ru=np.r_[m['ru'],hi],cn=m['cn']+[f'Z{k}' for k in range(N-n)],rn=[f'R{i}' for i in range(M)],off=m['off'],sense=m['sense'])
ax=AA@np.array(xn); print(mode,stat(q),'違反',max((q['rl']-ax).max(),(ax-q['ru']).max())); print('LP',lp(q)[:2],'最適 26756'); write(q,f'{p}.{mode}.mps')
