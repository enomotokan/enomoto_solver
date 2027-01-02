# 行 Σ_K z ≤ u·x (z は 0 以上、x は 0-1、u > 0、ほかの項なし) から z_k ≤ (z_k の上限)·x を、LP で破れるものだけ数回足す
import sys,numpy as np,scipy.sparse as sp,time
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'presgap_20270102/tools'))
from lib import *
p=sys.argv[1]; pre=len(sys.argv)>2 and sys.argv[2]=='pre'
m=read(__import__('os').environ.get('W','.')+'/'+p+'.mps.gz')
if pre: m=hpre(m)
R=m['A'].tocsr(); I=m['I']; lb,ub=m['lb'],m['ub']; pairs=[]
for i in range(R.shape[0]):
  cs=R.indices[R.indptr[i]:R.indptr[i+1]]; d=R.data[R.indptr[i]:R.indptr[i+1]]
  for sg,b in ((1,m['ru'][i]),(-1,-m['rl'][i])):
    if b!=0: continue
    neg=cs[sg*d<0]
    if len(neg)!=1: continue
    x=neg[0]
    if not(I[x]==1 and lb[x]==0 and ub[x]==1): continue
    K=cs[sg*d>0]
    if len(K)<2 or not all(lb[K]==0) or not all(np.isfinite(ub[K])): continue
    pairs+= [(k,x) for k in K]
pairs=list(set(pairs)); print(p,'対',len(pairs))
t=time.time(); v0,st,y,_,_=lp(m,tl=300); print('LP',v0,st)
A=m['A'].tocsc(); n=A.shape[1]; added=set(); M=m
for it in range(8):
  new=[(k,x) for k,x in pairs if (k,x) not in added and y[k]>ub[k]*y[x]+1e-6]
  if not new: break
  added|=set(new)
  r=np.arange(len(new)); rows=np.r_[r,r]; cols=np.r_[[k for k,_ in new],[x for _,x in new]]; vals=np.r_[np.ones(len(new)),-ub[[k for k,_ in new]]]
  B=sp.csc_matrix((vals,(rows,cols)),shape=(len(new),n)); M=dict(M); M['A']=sp.vstack([M['A'],B]).tocsc(); M['rl']=np.r_[M['rl'],np.full(len(new),-np.inf)]; M['ru']=np.r_[M['ru'],np.zeros(len(new))]; M['rn']=list(M['rn'])+[f'VI{it}_{q}' for q in range(len(new))]
  v,st,y,_,_=lp(M,tl=300); print(' 回',it,'足す',len(new),'LP',v,st,round(time.time()-t,1))
if len(sys.argv)>3: write(M,__import__('os').environ.get('W','.')+'/'+p+'_vi.mps'); print('書いた',len(added))
