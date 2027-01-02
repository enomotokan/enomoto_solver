import sys,numpy as np,scipy.sparse as sp,highspy,importlib.util
import os; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'presgap_20270102/tools'))
from lib import *
spec=importlib.util.spec_from_file_location('d',str(__import__('pathlib').Path(__file__).parent/'dcc.py'))
sys.argv=['x','dws008-01']; D=importlib.util.module_from_spec(spec); spec.loader.exec_module(D)
def mip(m):
  h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.passModel(toh(m)); h.run()
  return h.getModelStatus(), h.getInfo().objective_function_value
rng=np.random.default_rng(1); bad=0; neg=0
for it in range(120):
  g=rng.integers(2,4); K=rng.integers(1,3)   # 格子 g×g 点、区分の数 K
  rows=[];cols=[];vals=[];rl=[];ru=[];c=[];lb=[];ub=[];I=[]
  def col(ci,l,u,ii): c.append(ci); lb.append(l); ub.append(u); I.append(ii); return len(c)-1
  def row(ent,l,u):
    r=len(rl); rl.append(l); ru.append(u)
    for j,v in ent: rows.append(r); cols.append(j); vals.append(v)
  xs=[];fs=[]
  for k in range(K):
    z=col(rng.normal(),0,1,1)
    L={(a,b):col(0,0,1,0) for a in range(g) for b in range(g)}
    tris=[]
    for a in range(g-1):
      for b in range(g-1):
        sq=[(a,b),(a+1,b),(a,b+1),(a+1,b+1)]
        if (a+b)%2==0: tt=[(sq[0],sq[1],sq[3]),(sq[0],sq[2],sq[3])]
        else: tt=[(sq[0],sq[1],sq[2]),(sq[1],sq[2],sq[3])]
        for t in tt: tris.append((col(0,0,1,1),t))
    for v,l in L.items(): row([(l,1)]+[(y,-1) for y,t in tris if v in t],-1e30,0)
    row([(l,1) for l in L.values()]+[(z,-1)],0,0); row([(y,1) for y,_ in tris]+[(z,-1)],0,0)
    F=rng.normal(size=(g,g))*3; X=rng.normal(size=(g,g))
    f=col(1,-1e30,1e30,0); row([(f,1)]+[(l,-F[v]) for v,l in L.items()],0,0)
    x=col(0,-1e30,1e30,0); row([(x,1)]+[(l,-X[v]) for v,l in L.items()],0,0); xs.append(x)
  row([(x,1) for x in xs],rng.normal()-0.5,1e30)
  n=len(c); A=sp.csc_matrix((vals,(rows,cols)),shape=(len(rl),n))
  m={'A':A,'c':np.array(c),'lb':np.array(lb),'ub':np.array(ub),'rl':np.array(rl),'ru':np.array(ru),'I':np.array(I),
     'cn':[f'x{j}' for j in range(n)],'rn':[f'r{i}' for i in range(len(rl))],'off':0.0,'sense':highspy.ObjSense.kMinimize}
  # 検出
  R=A.tocsr(); V={}
  import collections; V=collections.defaultdict(set)
  for i in range(R.shape[0]):
    s,e=R.indptr[i],R.indptr[i+1]; cs=R.indices[s:e]; d=R.data[s:e]
    if m['ru'][i]!=0 or m['rl'][i]>-1e20 or e-s<2: continue
    pos=cs[d==1]; ng=cs[d==-1]
    if len(pos)==1 and len(ng)==e-s-1 and I[pos[0]]==0 and all(I[j]==1 for j in ng): V[pos[0]]|=set(ng)
  T=collections.defaultdict(set)
  for l,ts in V.items():
    for t in ts: T[t].add(l)
  a=mip(m); b=mip(D.build(m,T))
  T2={t:set(ls) for t,ls in T.items()}; t0=next(iter(T2)); T2[t0]=set(list(T2[t0])[:2])  # 負の対照: 三角形の頂点を 1 つ落とす
  cN=mip(D.build(m,T2))
  same=lambda u,v:(str(u[0])==str(v[0])) and (abs(u[1]-v[1])<1e-6 if 'Optimal' in str(u[0]) else True)
  bad+= not same(a,b); neg+= not same(a,cN)
print('ずれ',bad,'/120','負の対照でずれた',neg)
