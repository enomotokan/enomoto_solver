# 乱数の「選んだ 2 点の組」の問題: 束ねた行 Σ_j z_ij ≤ u x_i・Σ_i z_ij ≤ u y_j だけの元と、z ≤ x・z ≤ y を足した形の MIP 最適値を比べる。負の対照は z ≤ x − 0.5 相当 (右辺 −0.5)
import sys,numpy as np,scipy.sparse as sp,highspy
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'presgap_20270102/tools'))
from lib import *
def mip(m):
  h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.passModel(toh(m)); h.run()
  return str(h.getModelStatus()), h.getInfo().objective_function_value
rng=np.random.default_rng(3); bad=neg=0; N=150
for it in range(N):
  n=int(rng.integers(3,6)); k=int(rng.integers(1,3)); u=int(rng.integers(1,n+1))
  c=[];lb=[];ub=[];I=[];rows=[];cols=[];vals=[];rl=[];ru=[]
  def col(ci,l,uu,ii): c.append(ci); lb.append(l); ub.append(uu); I.append(ii); return len(c)-1
  def row(ent,l,uu):
    r=len(rl); rl.append(l); ru.append(uu)
    for j,v in ent: rows.append(r); cols.append(j); vals.append(v)
  X=[col(0,0,1,1) for _ in range(n)]; Y=[col(0,0,1,1) for _ in range(n)]
  for i in range(n): row([(X[i],1),(Y[i],1)],-1e30,1)
  row([(x,1) for x in X],k,k); row([(y,1) for y in Y],k,k)
  Z={(i,j):col(0,0,1,1) for i in range(n) for j in range(n) if i!=j}
  for i in range(n): row([(Z[i,j],1) for j in range(n) if j!=i]+[(X[i],-u)],-1e30,0)
  for j in range(n): row([(Z[i,j],1) for i in range(n) if i!=j]+[(Y[j],-u)],-1e30,0)
  S=[col(-1,0,rng.uniform(0.5,2),0) for _ in range(3)]
  for s in S: row([(s,-1)]+[(z,rng.uniform(0,1)) for z in Z.values() if rng.random()<0.5],0,1e30)
  nr0=len(rl)
  def form(off):
    rr=list(rows);cc=list(cols);vv=list(vals);l2=list(rl);u2=list(ru)
    for (i,j),z in Z.items():
      for t in (X[i],Y[j]):
        r=len(l2); l2.append(-1e30); u2.append(off); rr+=[r,r]; cc+=[z,t]; vv+=[1,-1]
    A=sp.csc_matrix((vv,(rr,cc)),shape=(len(l2),len(c)))
    return {'A':A,'c':np.array(c,float),'lb':np.array(lb,float),'ub':np.array(ub,float),'rl':np.array(l2,float),'ru':np.array(u2,float),'I':np.array(I),
            'cn':[f'x{j}' for j in range(len(c))],'rn':[f'r{i}' for i in range(len(l2))],'off':0.0,'sense':highspy.ObjSense.kMinimize}
  A=sp.csc_matrix((vals,(rows,cols)),shape=(len(rl),len(c)))
  m0={'A':A,'c':np.array(c,float),'lb':np.array(lb,float),'ub':np.array(ub,float),'rl':np.array(rl,float),'ru':np.array(ru,float),'I':np.array(I),
      'cn':[f'x{j}' for j in range(len(c))],'rn':[f'r{i}' for i in range(len(rl))],'off':0.0,'sense':highspy.ObjSense.kMinimize}
  a=mip(m0); b=mip(form(0)); d=mip(form(-0.5))
  same=lambda p,q:p[0]==q[0] and (abs(p[1]-q[1])<1e-6 or 'Optimal' not in p[0])
  bad+=not same(a,b); neg+=not same(a,d)
print('ずれ',bad,'/',N,'負の対照でずれた',neg)
