# snowy: 面積と双対の実行可能関数の行の緩和 (時刻ごと)。python3 sn2.py snowy.mps.gz [H]
import sys; from pathlib import Path; sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'presgap_20270102/tools'))
from lib import *
import itertools, time
m=read(sys.argv[1]); n=21; ix={k:i for i,k in enumerate(m['cn'])}
p=m['rl'][:21].astype(int); w=m['c'][21:42]; sx=101-m['ub'][[ix[f'C{1303+i}'] for i in range(21)]].astype(int); sy=101-m['ub'][[ix[f'C{1324+i}'] for i in range(21)]].astype(int)
L=100
from fractions import Fraction as F
def fam():
    yield 'id',lambda x:F(x,L)
    for k in range(1,9): yield f'u{k}',lambda x,k=k: F(x,L) if (k+1)*x%L==0 else F((k+1)*x//L,k)
    for e in sorted(set(sx)|set(sy)):
        if 2*e<=L: yield f'U{e}',lambda x,e=e: F(0) if x<e else F(x,L) if x<=L-e else F(1)
        if 2*e<=L: yield f'p{e}',lambda x,e=e: F(0) if x<e else F(1,L//e) if 2*x<=L else 1-F((L-x)//e,L//e)
R={}
for (a,f),(b,g) in itertools.product(list(fam()),repeat=2):
    v=tuple(f(int(x))*g(int(y)) for x,y in zip(sx,sy))
    if sum(v)>1: R.setdefault(v,(a,b))
V0=list(R); 
# 支配された行を除く
V0.sort(key=lambda v:-sum(v)); K=[]
for v in V0:
    if not any(all(x<=y for x,y in zip(v,u)) for u in K): K.append(v)
print('行の型',len(R),'→',len(K),[R[k] for k in K[:12]])
H=int(sys.argv[2]) if len(sys.argv)>2 else 30
def solve(K,lpq=False,tl=40):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',3); h.setOptionValue('time_limit',float(tl))
    V=[[h.addVariable(0,1,obj=w[i]*(t+1+p[i]),type=highspy.HighsVarType.kContinuous if lpq else highspy.HighsVarType.kInteger) for t in range(H+1)] for i in range(n)]
    for i in range(n): h.addConstr(sum(V[i][1:],V[i][0]*1.)==1)
    for v in K:
      for t in range(H):
        q=[float(v[i])*V[i][s] for i in range(n) for s in range(H) if s<=t<=s+p[i] and v[i]]
        if q: h.addConstr(sum(q[1:],q[0])<=1+1e-9)
    t0=time.time(); h.run(); return round(h.getInfo().objective_function_value,4),round(time.time()-t0,2),h.getInfo().mip_node_count
idv=[v for v in R if R[v]==('id','id')]
print('面積だけ LP',solve(idv,True),'MIP',solve(idv)); print('全部 LP',solve(K,True),'MIP',solve(K))
