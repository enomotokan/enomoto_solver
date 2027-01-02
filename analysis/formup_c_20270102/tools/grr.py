# 行 Σ_l (a y_l + x_l) ≥ D (x_l ≤ u y_l、x は整数、y は 0-1) から、Σ y_l ≥ ⌈D/(a+u)⌉ を足す (名前によらない検出)
import sys,numpy as np,collections,scipy.sparse as sp
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'presgap_20270102/tools'))
from lib import *
p=sys.argv[1]; m=read(__import__('os').environ.get('W','.')+'/'+p+'.mps.gz'); R=m['A'].tocsr(); A=m['A'].tocsc(); I=m['I']; lb,ub=m['lb'],m['ub']
# x ≤ u y の対 (行 2 項、整数 x、0-1 の y)
vub={}
for i in range(R.shape[0]):
  s,e=R.indptr[i],R.indptr[i+1]
  if e-s!=2 or m['ru'][i]!=0 or m['rl'][i]>-1e20: continue
  cs=R.indices[s:e]; d=R.data[s:e]
  if (d>0).sum()==1 and (d<0).sum()==1:
    x=cs[d>0][0]; y=cs[d<0][0]
    if I[x]==1 and I[y]==1 and lb[y]==0 and ub[y]==1 and lb[x]==0: vub[x]=(y,-d[d<0][0]/d[d>0][0])
# 需要の行: 1 つの連続の列 t (下限 D) = Σ coef·整数 の等式 (t の下限が需要)
rows=[];cols=[];rhs=[]
for i in range(R.shape[0]):
  if m['rl'][i]!=m['ru'][i]: continue
  s,e=R.indptr[i],R.indptr[i+1]; cs=R.indices[s:e]; d=R.data[s:e]
  cont=cs[I[cs]==0]
  if len(cont)!=1: continue
  t=cont[0]; dt=d[cs==t][0]; D=lb[t]*(-dt) if dt<0 else None
  if dt>=0 or not np.isfinite(lb[t]) or lb[t]<=0: continue
  D=lb[t]-m['rl'][i]/(-dt) if m['rl'][i] else lb[t]
  # 0-1 の y の係数 a、x の係数 1、x ≤ u y
  ys={j:v/(-dt) for j,v in zip(cs,d) if j!=t and j not in vub}
  xs={j:v/(-dt) for j,v in zip(cs,d) if j in vub}
  cap=collections.defaultdict(float)
  for j,v in ys.items(): cap[j]+=v
  for j,v in xs.items(): cap[vub[j][0]]+=v*vub[j][1]
  if any(v<=0 for v in cap.values()) or any(not(I[j]==1 and ub[j]==1) for j in cap): continue
  # 1 本の y の出せる量の上限 w_y = cap[y] (y が入り x が上限)。被覆: Σ min(w,D)/D y ≥ 1 と、同じ w なら Σ y ≥ ⌈D/w⌉
  W=np.array(list(cap.values())); ks=list(cap.keys())
  if np.allclose(W,W[0]):
    r=len(rhs); rhs.append(np.ceil(D/W[0]-1e-9))
    for j in ks: rows.append(r); cols.append(j)
print('需要の行',len(rhs),'右辺',collections.Counter(rhs).most_common(6))
B=sp.csc_matrix((np.ones(len(rows)),(rows,cols)),shape=(len(rhs),A.shape[1]))
mm=dict(m); mm['A']=sp.vstack([A,B]).tocsc(); mm['rl']=np.r_[m['rl'],rhs]; mm['ru']=np.r_[m['ru'],np.full(len(rhs),np.inf)]; mm['rn']=list(m['rn'])+[f'GR{q}' for q in range(len(rhs))]
print('LP 元',lp(m,tl=300)[:2],'足した',lp(mm,tl=300)[:2])
write(mm,__import__('os').environ.get('W','.')+'/'+p+'_gr.mps')
