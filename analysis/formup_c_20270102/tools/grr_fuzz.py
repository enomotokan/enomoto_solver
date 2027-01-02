# 乱数の線の計画: 元と「Σ y ≥ ⌈D/(a+u)⌉」(検出は grr.py と同じ式) の MIP 最適値を比べる。負の対照は右辺 +1
import sys,numpy as np,scipy.sparse as sp,highspy,collections
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'presgap_20270102/tools'))
from lib import *
def mip(m):
  h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.passModel(toh(m)); h.run()
  return str(h.getModelStatus()), h.getInfo().objective_function_value
src=open(str(__import__('pathlib').Path(__file__).parent/'grr.py')).read()
body=src.split("p=sys.argv[1]; m=read(__import__('os').environ.get('W','.')+'/'+p+'.mps.gz');")[1].split("print('LP 元'")[0].split("\n",1)[1]
rng=np.random.default_rng(7); bad=neg=hit=0; N=150
for it in range(N):
  L=rng.integers(3,7); E=rng.integers(2,5); a=int(rng.integers(1,5)); u=int(rng.integers(1,7))
  inc=rng.random((E,L))<0.6
  for e in range(E):
    if not inc[e].any(): inc[e,rng.integers(L)]=True
  c=[];lb=[];ub=[];I=[];rows=[];cols=[];vals=[];rl=[];ru=[]
  def col(ci,l,uu,ii): c.append(ci); lb.append(l); ub.append(uu); I.append(ii); return len(c)-1
  def row(ent,l,uu):
    r=len(rl); rl.append(l); ru.append(uu)
    for j,v in ent: rows.append(r); cols.append(j); vals.append(v)
  Y=[col(rng.integers(5,20),0,1,1) for _ in range(L)]; X=[col(rng.integers(1,5),0,u,1) for _ in range(L)]
  for l in range(L): row([(X[l],1),(Y[l],-u)],-1e30,0)
  for e in range(E):
    ls=np.where(inc[e])[0]; D=float(rng.integers(1,(a+u)*len(ls)+1))
    t=col(0,D,1e30,0); row([(t,-1)]+[(Y[l],a) for l in ls]+[(X[l],1) for l in ls],0,0)
  n=len(c); A=sp.csc_matrix((vals,(rows,cols)),shape=(len(rl),n))
  m={'A':A,'c':np.array(c,float),'lb':np.array(lb,float),'ub':np.array(ub,float),'rl':np.array(rl,float),'ru':np.array(ru,float),'I':np.array(I),
     'cn':[f'x{j}' for j in range(n)],'rn':[f'r{i}' for i in range(len(rl))],'off':0.0,'sense':highspy.ObjSense.kMinimize}
  g={'m':m,'sp':sp,'np':np,'collections':collections,'lp':lp}
  exec("R=m['A'].tocsr(); A=m['A'].tocsc(); I=m['I']; lb,ub=m['lb'],m['ub']\n"+body,g)
  mm=g['mm']; hit+=len(g['rhs'])>0
  a0=mip(m); a1=mip(mm)
  m2=dict(mm); m2['rl']=mm['rl'].copy(); m2['rl'][len(rl):]+=1; a2=mip(m2)
  same=lambda p,q:p[0]==q[0] and (abs(p[1]-q[1])<1e-6 or 'Optimal' not in p[0])
  bad+=not same(a0,a1); neg+=not same(a0,a2)
print('当たり',hit,'/',N,'ずれ',bad,'負の対照でずれた',neg)
