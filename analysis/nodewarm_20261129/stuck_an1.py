import numpy as np, scipy.sparse as sp, scipy.sparse.linalg as sla, collections, sys, pickle
L=open('stuck.txt').read().split('\n')
h=L[0].split(); m=int(h[1]); nt=int(h[3]); r=int(h[5])
b=np.array(L[1].split()[1:],float); lb=np.array(L[2].split()[1:],float); ub=np.array(L[3].split()[1:],float); c=np.array(L[4].split()[1:],float)
basis=np.array(L[5].split()[1:],int); nb=L[6].split()[1]
t=np.array([l.split() for l in L[7:] if l],dtype=float)
A=sp.csc_matrix((t[:,2],(t[:,0].astype(int),t[:,1].astype(int))),shape=(m,nt))
no=nt-m
pickle.dump((m,nt,r,b,lb,ub,c,basis,nb,A),open('stuck.pkl','wb'))
sl=np.arange(no,nt)
eq=lb[sl]==ub[sl]
print("m",m,"n_orig",no,"nnz",A.nnz,"eq rows",eq.sum(),"slack cols are unit?",abs(A[:,no:]-sp.identity(m)).sum()<1e-9)
print("basic slacks",(basis>=no).sum(),"basic structurals",(basis<no).sum())
nbs=collections.Counter(nb); print("nb status",nbs)
