# 2 次元の区分線形の CC 形 (λ_v <= Σ_{t∋v} y_t, Σ_t y_t = z) を見つけ、DCC 形 (μ_{t,v}) を足す
import sys,numpy as np,collections,scipy.sparse as sp
import os; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'presgap_20270102/tools'))
from lib import *
p=sys.argv[1]; S=''+os.environ.get("W",".")+'/'
m=read(S+p+'.mps.gz'); A=m['A'].tocsc(); R=A.tocsr(); I=m['I']; n=A.shape[1]
binr=lambda j:I[j]==1 and m['lb'][j]==0 and m['ub'][j]==1
# 頂点の行: λ (連続 [0,1]) 1 つが +1、ほかは 0-1 の y が -1、右辺 <= 0
V=collections.defaultdict(set)  # λ -> 三角形の組
for i in range(R.shape[0]):
  s,e=R.indptr[i],R.indptr[i+1]; cols=R.indices[s:e]; d=R.data[s:e]
  if m['ru'][i]!=0 or m['rl'][i]>-1e20 or e-s<2: continue
  pos=cols[d==1]; neg=cols[d==-1]
  if len(pos)==1 and len(neg)==e-s-1 and I[pos[0]]==0 and m['ub'][pos[0]]==1 and all(binr(j) for j in neg):
    V[pos[0]]|=set(neg)
T=collections.defaultdict(set)
for l,ts in V.items():
  for t in ts: T[t].add(l)
print('頂点',len(V),'三角形',len(T),'頂点の数の分布',collections.Counter(len(v) for v in T.values()))
# 三角形の組ごと (Σ y = z の行) を確かめる
np.save(S+p+'_T.npy',np.array([(t,l) for t,ls in T.items() for l in ls]))
def build(m,T,keep=True):
  A=m['A'].tocsc(); n=A.shape[1]; r0=A.shape[0]
  pairs=[(t,l) for t,ls in T.items() for l in sorted(ls)]
  k=len(pairs); rows=[];cols=[];vals=[]
  lam=sorted({l for _,l in pairs}); li={l:i for i,l in enumerate(lam)}
  tri=sorted(T); ti={t:i for i,t in enumerate(tri)}
  for q,(t,l) in enumerate(pairs):
    c=n+q
    rows+= [r0+li[l], r0+len(lam)+ti[t]]; cols+=[c,c]; vals+=[-1,1]
  for l in lam: rows.append(r0+li[l]); cols.append(l); vals.append(1)
  for t in tri: rows.append(r0+len(lam)+ti[t]); cols.append(t); vals.append(-1)
  nr=r0+len(lam)+len(tri); N=n+k
  B=sp.csc_matrix((vals,(rows,cols)),shape=(nr,N))
  A2=sp.vstack([sp.hstack([A,sp.csc_matrix((r0,k))]),sp.csc_matrix((nr-r0,N))]).tocsc()+B
  mm=dict(m); mm['A']=A2.tocsc()
  mm['c']=np.r_[m['c'],np.zeros(k)]; mm['lb']=np.r_[m['lb'],np.zeros(k)]; mm['ub']=np.r_[m['ub'],np.ones(k)]
  mm['I']=np.r_[m['I'],np.zeros(k,dtype=m['I'].dtype)]; mm['cn']=list(m['cn'])+[f'MU{q}' for q in range(k)]
  mm['rl']=np.r_[m['rl'],np.zeros(nr-r0)]; mm['ru']=np.r_[m['ru'],np.zeros(nr-r0)]; mm['rn']=list(m['rn'])+[f'DCC{i}' for i in range(nr-r0)]
  return mm
if __name__=='__main__' and len(sys.argv)>2:
  mm=build(m,T); print('LP 元',lp(m,tl=100)[:2],'DCC',lp(mm,tl=200)[:2])
  write(mm,S+p+'_dcc.mps'); print('書いた')
