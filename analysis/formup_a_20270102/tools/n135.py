from lib import *; import pickle,os
W=os.environ['W']; m,g=pickle.load(open(f'{W}/w/neos-1354092.pkl','rb')); A=m['A'].tocsr(); N=m['cn']; C=m['A'].tocsc(); x=np.load(f'{W}/w/neos-1354092.opt.npy')
F={}; 
for i in range(A.shape[0]):
    J=A.indices[A.indptr[i]:A.indptr[i+1]];V=A.data[A.indptr[i]:A.indptr[i+1]]; f=[j for j in J if N[j][0]=='F']
    if len(f)==1 and len(J)>2: F[N[f[0]]]=[int(N[j][1:5]) for j in J if N[j][0]=='X']
lim={}
for i in range(A.shape[0]):
    J=A.indices[A.indptr[i]:A.indptr[i+1]]
    if len(J)==2:
        f=[N[j] for j in J if N[j][0]=='F']
        if f: lim.setdefault(f[0],[]).append((m['rl'][i],m['ru'][i]))
ng=sorted({f.split('_')[0] for f in F}); X=collections.defaultdict(set)
for n in N:
    if n[0]=='X': a,b=n[1:].split('_'); X[int(a)].add(int(b))
print('人',len(X),'選べる組の数',collections.Counter(len(v) for v in X.values()).most_common(8),'組',collections.Counter(b for v in X.values() for b in v))
fc={n:m['c'][j] for j,n in enumerate(N) if m['c'][j]}; print('A の費用',collections.Counter(fc.values()))
S={}; 
for f in ng: S[f]=set().union(*(set(F[f'{f}_{k}']) for k in range(1,8) if f'{f}_{k}' in F))
memb=collections.Counter(sum(i in s for s in S.values()) for i in X); print('人ごとの特徴の数',sorted(memb.items()))
for f in ng: n=len(S[f]); t=sorted({(-a[0][1] if a[0][1]<0 else a[0][1]) for k,a in lim.items() if k.startswith(f+'_')}); print(f,'人数',n,'余り',n%7,'目標',t,'A の最適',x[N.index('A'+f[1:])] if 'A'+f[1:] in N else None, end=' | ')
