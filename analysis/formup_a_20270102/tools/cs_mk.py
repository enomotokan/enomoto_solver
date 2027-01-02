"""csched007 のほどいた形の MPS: add = 鎖を残して容量の行を足す、rep = 鎖と z を消して容量の行に置き換える"""
from lib import *; import pickle,os
W=os.environ['W']; m,g=pickle.load(open(f'{W}/w/csched007.pkl','rb')); val,Z=pickle.load(open(f'{W}/w/cs.pkl','rb')); n=len(m['c']); rows=[(e,m['lb'][z]-k,m['ub'][z]-k) for z,(e,k) in val.items() if e]
seen={}; 
for e,l,h in rows: seen[frozenset(e.items())]=(e,l,h)
rows=list(seen.values()); print('容量の行',len(rows)); M=sp.lil_matrix((len(rows),n))
for i,(e,_,_) in enumerate(rows):
    for j,v in e.items(): M[i,j]=round(v,9)
hi=np.array([h for *_,h in rows]); lo=np.full(len(rows),-INF); x=np.load(f'{W}/w/csched007.opt.npy'); print('最適解の破れ',(M@x-hi).max())
ad=dict(m,A=sp.vstack([m['A'],M.tocsc()]).tocsc(),rl=np.r_[m['rl'],lo],ru=np.r_[m['ru'],hi],rn=m['rn']+[f'cap{i}' for i in range(len(rows))])
A=ad['A'].tocsr(); zz=np.zeros(n,bool); zz[Z]=True; k=~(np.asarray((abs(A[:,np.where(zz)[0]])).sum(1)).ravel()>0); c=np.where(~zz)[0]
re_=dict(ad,A=A[np.where(k)[0]][:,c].tocsc(),rl=ad['rl'][k],ru=ad['ru'][k],c=m['c'][c],lb=m['lb'][c],ub=m['ub'][c],I=m['I'][c],cn=[m['cn'][j] for j in c],rn=[r for r,a in zip(ad['rn'],k) if a])
for nm,q in (('元',m),('add',ad),('rep',re_)): print(nm,stat(q),'LP',lp(q)[0]); nm=='元' or write(q,f'{W}/w/cs_{nm}.mps')
