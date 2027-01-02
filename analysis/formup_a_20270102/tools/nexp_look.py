from lib import *; import pickle,os
W=os.environ['W']; m,g=pickle.load(open(f'{W}/w/nexp-150-20-8-5.pkl','rb')); N=m['cn']; A=m['A'].tocsr(); x=np.load(f'{W}/w/nexp-150-20-8-5.opt.npy'); c=m['c']
cost=collections.defaultdict(dict); cap={}
for j,n in enumerate(N):
    if n[0]=='x': _,e,k=n.split('.'); cost[int(e)][int(k)]=c[j]
k0=collections.Counter(tuple(v[k] for k in sorted(v)) for v in cost.values()); print('費用の段の種類',len(k0),k0.most_common(6))
for i in range(A.shape[0]):
    if m['rn'][i].startswith('AVUB'):
        s,e=A.indptr[i:i+2]; cap[i]=tuple(sorted(-v for v in A.data[s:e] if v<0))
print('容量の段',collections.Counter(cap.values()).most_common(5))
d=[(m['rl'][i],m['ru'][i]) for i in range(A.shape[0]) if m['rn'][i].startswith('DEM')]; print('需要',collections.Counter(d))
us=[(n,x[j]) for j,n in enumerate(N) if n[0]=='x' and x[j]>.5]; print('使う枝',len(us),collections.Counter(n.split('.')[2] for n,_ in us),'費用',collections.Counter(c[N.index(n)] for n,_ in us))
y=[x[j] for j,n in enumerate(N) if n[0]=='y' and x[j]>1e-6]; print('流れ',collections.Counter(np.round(y,3)).most_common(12))
