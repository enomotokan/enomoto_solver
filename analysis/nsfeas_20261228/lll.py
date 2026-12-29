import sys,numpy as np
sys.path.insert(0,'.')
from rdmps import read
rows,obj,cols,rhs,rng,bnd,integ=read(sys.argv[1])
rl=[r for r in rows if r!=obj]; ri={r:i for i,r in enumerate(rl)}; cn=list(cols); n=len(cn); m=len(rl)
A=np.zeros((m,n+1),dtype=np.int64)
for j,c in enumerate(cn):
    for r,v in cols[c].items():
        if r!=obj: A[ri[r],j]=int(v)
for r in rl: A[ri[r],n]=int(rhs.get(r,0))   # 右辺も最後の列として一緒に変換する (LLL の長さには入れない)
def lll(B,delta=0.99):
    B=B.copy(); k=len(B)
    def gs(B):
        Bf=B[:, :-1].astype(float); Q=np.zeros_like(Bf); mu=np.zeros((k,k)); nb=np.zeros(k)
        for i in range(k):
            v=Bf[i].copy()
            for j in range(i):
                mu[i,j]=Bf[i]@Q[j]/nb[j]; v-=mu[i,j]*Q[j]
            Q[i]=v; nb[i]=v@v
        return mu,nb
    mu,nb=gs(B); i=1; it=0
    while i<k and it<100000:
        it+=1
        for j in range(i-1,-1,-1):
            q=int(round(mu[i,j]))
            if q:
                B[i]-=q*B[j]; mu,nb=gs(B)
        if nb[i] >= (delta-mu[i,i-1]**2)*nb[i-1]: i+=1
        else:
            B[[i,i-1]]=B[[i-1,i]]; mu,nb=gs(B); i=max(i-1,1)
    return B
R=lll(A)
for row in R:
    v=row[:-1]; nz=v[v!=0]
    print('nnz',len(nz),'min',nz.min() if len(nz) else 0,'max',nz.max() if len(nz) else 0,'neg',int((nz<0).sum()),'rhs',row[-1],'|v|^2',int(v@v))
np.save('lllrows.npy',R)
