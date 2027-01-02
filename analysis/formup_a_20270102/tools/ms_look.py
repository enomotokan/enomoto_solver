from lib import *; import pickle,os
W=os.environ['W']
m,g=pickle.load(open(f'{W}/w/milo-v12-6-r2-40-1.pkl','rb')); N=m['cn']; A=m['A'].tocsr(); x=np.load(f'{W}/w/milo-v12-6-r2-40-1.opt.npy'); r=lp(m); y=r[2]; C=A.tocsc()
def sh(i,k=14): s,e=A.indptr[i:i+2]; return f"{m['rn'][i]} n={e-s} "+' '.join(f"{v:+.4g}{N[j]}" for j,v in list(zip(A.indices[s:e],A.data[s:e]))[:k])+f" [{m['rl'][i]:g},{m['ru'][i]:g}]"
print('LP',r[0]); 
for i in range(40): 
    X=[N.index(f'{a}_{i}') for a in ('x','q','sigma','psi')]; print(i,'費用',round(float(m['c'][X[0]]),1),'最適 x,q,σ,ψ',[round(float(x[j]),4) for j in X],'LP',[round(float(y[j]),4) for j in X]) if i<14 else 0
bl=[N.index(f'x_{i}') for i in range(210)]; d=sorted(((m['c'][j]*(x[j]-y[j]),N[j],x[j],y[j]) for j in bl),reverse=True)[:12]; print('差の大きい部材',[(round(float(a)),b,round(float(u),1),round(float(v),1)) for a,b,u,v in d])
j=N.index('x_0'); [print(sh(i)) for i in C.indices[C.indptr[j]:C.indptr[j+1]]]; [print(sh(i)) for i in range(A.shape[0]) if m['rl'][i]==m['ru'][i] and not m['I'][A.indices[A.indptr[i]:A.indptr[i+1]]].any() and 'Dis' not in m['rn'][i] and abs(m['rl'][i])>1e-9][:20]
print('q を含む等式の例'); q=[i for i in range(A.shape[0]) if m['rl'][i]==m['ru'][i] and all(N[j][0]=='q' for j in A.indices[A.indptr[i]:A.indptr[i+1]])]; print(len(q),collections.Counter(m['rl'][i] for i in q)); print(collections.Counter((m['lb'][N.index(f'q_{i}')],m['ub'][N.index(f'q_{i}')]) for i in range(210)).most_common(4))
print('固定・範囲のある列',[(N[j],m['lb'][j],m['ub'][j]) for j in range(len(N)) if N[j][0] in 'qd' and m['lb'][j]>-1e19][:10])
