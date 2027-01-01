from d4 import *; import sys
m=pickle.load(open('doon_h.pkl','rb')); rows,drp,kill,cl=project(m,'thr'); A=m['A'].tocsr(); n=A.shape[1]; keep=~drp; C=m['A'].tocsc()
# 各しきい値の行に対応するクリーク行 ΣY + Σ(N\X) <= 1。N は同じつり合いの行の反対側
Rr=[];ru=[];bal={}
M=sp.lil_matrix((len(rows),n))
k=0
for Y,X in rows:
    y=next(iter(Y)); 
    i=[i for i in C.indices[C.indptr[next(iter(X))]:C.indptr[next(iter(X))+1]] if keep[i] and m['ru'][i]==0 and A[i,y]!=0 and m['rl'][i]==0]
    i=max(i,key=lambda i:A[i].nnz); j=A.indices[A.indptr[i]:A.indptr[i+1]]; v=A.data[A.indptr[i]:A.indptr[i+1]]; s=-A[i,y]; N=set(j[v*s>0])
    for x in Y: M[k,x]=1
    for x in N-X: M[k,x]=1
    k+=1
q=dict(m); q['A']=sp.vstack([A[keep],M.tocsr()]).tocsc(); q['rl']=np.r_[m['rl'][keep],np.full(k,-INF)]; q['ru']=np.r_[m['ru'][keep],np.ones(k)]; q['rn']=[x for x,w in zip(m['rn'],keep) if w]+[f'T{i}' for i in range(k)]
r=lp(q); print('clq',stat(q),'LP',r[:2],flush=True); 
# つり合いの行の流れの量と、分数の数
x=r[2]; f=(abs(x-np.round(x))>1e-6)&(m['ub']==1); print('分数',f.sum()); pickle.dump(q,open('doon_clq.pkl','wb'))
