import sys; sys.path.insert(0,sys.argv[0].rsplit('/',1)[0])
from lib import *
m=read(sys.argv[1]); print(stat(m)); A=m['A'].tocsr(); I=m['I']; B=I&(m['lb']>=0)&(m['ub']<=1)
pre=lambda s: re.sub(r'\d+','#',s)
print(collections.Counter(pre(x) for x in m['cn']).most_common(15)); print(collections.Counter(pre(x) for x in m['rn']).most_common(15))
K=collections.defaultdict(list)
for i in range(A.shape[0]):
    s,e=A.indptr[i:i+2]; j=A.indices[s:e]; v=A.data[s:e]
    t=''.join('B' if B[q] else 'I' if I[q] else 'C' for q in j)
    ct=collections.Counter((a,float(x) if abs(x)==1 else ('+' if x>0 else '-')) for a,x in zip(t,v))
    def b(n): return n if n<=3 else '4-9' if n<10 else '10+'
    sense='=' if m['rl'][i]==m['ru'][i] else '<=' if m['rl'][i]==-INF else '>=' if m['ru'][i]==INF else 'R'
    rhs=m['ru'][i] if sense!='>=' else m['rl'][i]
    K[(tuple(sorted((k[0],str(k[1]),b(c)) for k,c in ct.items())),sense,rhs if abs(rhs)<=2 else 'big')].append(i)
for k,v in sorted(K.items(),key=lambda x:-len(x[1]))[:22]:
    i=v[0]; s,e=A.indptr[i:i+2]; print(len(v),k); print('     ',m['rn'][i],' '.join(f"{x:+g} {m['cn'][j]}" for j,x in list(zip(A.indices[s:e],A.data[s:e]))[:8]),m['rl'][i],m['ru'][i])
nz=m['c']!=0; print('cost nz',nz.sum(),'range',np.unique(m['c'][nz])[:12],'by B/I/C',(nz&B).sum(),(nz&I&~B).sum(),(nz&~I).sum())
