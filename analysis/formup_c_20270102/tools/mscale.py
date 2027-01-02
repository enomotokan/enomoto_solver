# 整数の行の「M の倍数の群 L + 小さな部分 s」を、L ≤ ⌊(β − s)/M⌋ (s に一次) に置き換えた行を足す
import sys; sys.path.insert(0,str(__import__('pathlib').Path(__file__).parent))
import sys,numpy as np,collections,scipy.sparse as sp
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'presgap_20270102/tools'))
from lib import *
def find(m,maxv=64):
  A=m['A'].tocsr(); I=m['I']; lb,ub=m['lb'],m['ub']; out=[]
  for i in range(A.shape[0]):
    s,e=A.indptr[i],A.indptr[i+1]; cs=A.indices[s:e]; d=A.data[s:e]
    if e-s<2 or not all(I[cs]==1): continue
    M=np.max(np.abs(d)); q=d/M
    G=np.isclose(q,np.round(q),atol=1e-12)&(np.abs(np.round(q))>=1)
    Sx=cs[~G]; Sa=d[~G]
    if len(Sx)!=1 or G.sum()<1: continue
    j=Sx[0]; a=Sa[0]
    if not(np.isfinite(lb[j]) and np.isfinite(ub[j])) or ub[j]-lb[j]>maxv: continue
    if abs(a)*(ub[j]-lb[j])>=M: continue
    for sg,b in ((1,m['ru'][i]),(-1,-m['rl'][i])):   # sg·(M L + a x) ≤ b
      if not np.isfinite(b) or abs(b)>1e15: continue
      vs=np.arange(lb[j],ub[j]+1)
      f=np.floor((b-sg*a*vs)/M+1e-9)
      # L' = sg·Σ q_g x_g ≤ f(v)  を一次で: f が v に一次なら
      if len(vs)==1: dl=0.0
      else:
        dl=(f[-1]-f[0])/(vs[-1]-vs[0])
        if not np.allclose(f,f[0]+dl*(vs-vs[0])): continue
      # 元より強い時だけ (同じなら要らない): 元は L ≤ (b − sg a v)/M
      if np.allclose(f,(b-sg*a*vs)/M): continue
      gcols=cs[G]; gq=sg*np.round(q[G])
      out.append((i,gcols,gq,j,dl,f[0]-dl*vs[0]))   # Σ gq x_g − dl·x_j ≤ f0'
  return out
def add(m,F):
  A=m['A'].tocsc(); n=A.shape[1]; r0=A.shape[0]; rows=[];cols=[];vals=[];ru=[]
  for r,(i,gc,gq,j,dl,c0) in enumerate(F):
    for c,v in zip(gc,gq): rows.append(r); cols.append(c); vals.append(v)
    if dl: rows.append(r); cols.append(j); vals.append(-dl)
    ru.append(c0)
  B=sp.csc_matrix((vals,(rows,cols)),shape=(len(F),n))
  mm=dict(m); mm['A']=sp.vstack([A,B]).tocsc(); mm['rl']=np.r_[m['rl'],np.full(len(F),-np.inf)]; mm['ru']=np.r_[m['ru'],ru]
  mm['rn']=list(m['rn'])+[f'MS{q}' for q in range(len(F))]; return mm
if __name__=='__main__':
  import time
  p=sys.argv[1]; m=read(__import__('os').environ.get('W','.')+'/'+p+'.mps.gz')
  t=time.time(); F=find(m); print(p,'行',len(F),'秒',round(time.time()-t,2), 'L の列の数',collections.Counter(len(f[1]) for f in F).most_common(5))
  if F:
    mm=add(m,F); a=lp(m,tl=300)[:2]; b=lp(mm,tl=300)[:2]; print('LP 元',a,'足した',b)
    if len(sys.argv)>2: write(mm,__import__('os').environ.get('W','.')+'/'+p+'_ms.mps'); print('書いた')
