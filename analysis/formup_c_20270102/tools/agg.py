# 束ねた含意の行 (Σ_{k∈K} c·x_k + Σ_j a_j y_j ≥ b、x は 0/1 の値、y は少数の 0/1 の値) を、x_k ≥ h(y) に分ける
import sys; sys.path.insert(0,str(__import__('pathlib').Path(__file__).parent))
import sys,numpy as np,collections,itertools,scipy.sparse as sp
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'presgap_20270102/tools'))
from lib import *
def intval(m):
  # 0-1 の値を取る列: 整数の [0,1] と、「連続 [0,1] = 0-1 の列の和」の等式で決まる列
  A=m['A'].tocsr(); I=m['I']; lb,ub=m['lb'],m['ub']
  b01=(I==1)&(lb==0)&(ub==1); iv=b01.copy()
  for i in range(A.shape[0]):
    if m['rl'][i]!=m['ru'][i] or m['rl'][i]!=0: continue
    s,e=A.indptr[i],A.indptr[i+1]; cs=A.indices[s:e]; d=A.data[s:e]
    ng=cs[d==-1]; ps=cs[d==1]
    for one,rest in ((ng,ps),(ps,ng)):
      if len(one)==1 and len(rest)==e-s-1 and I[one[0]]==0 and lb[one[0]]==0 and ub[one[0]]==1 and all(b01[rest]): iv[one[0]]=True
  return iv
def find(m,ymax=4,kmin=2):
  A=m['A'].tocsr(); iv=intval(m); out=[]
  for i in range(A.shape[0]):
    s,e=A.indptr[i],A.indptr[i+1]; cs=A.indices[s:e]; d=A.data[s:e]
    for sg,b in ((1,m['rl'][i]),(-1,-m['ru'][i])):
      if not np.isfinite(b) or abs(b)>1e20: continue
      dd=sg*d
      vals=collections.Counter(np.round(dd,9))
      for cv,cnt in vals.items():
        if cv<=0 or cnt<kmin: continue
        K=cs[np.isclose(dd,cv)]; Y=cs[~np.isclose(dd,cv)]; a=dd[~np.isclose(dd,cv)]
        if len(Y)>ymax or not all(iv[K]) or not all(iv[Y]): continue
        pts=[];ok=True
        for yy in itertools.product((0,1),repeat=len(Y)):
          g=(b-np.dot(a,yy))/cv
          if g>1e-9:
            if abs(g-len(K))>1e-9: ok=False;break
            pts.append(yy)
        if ok and len(pts)==1: out.append((i,K,Y,pts[0]))
  return out
def add(m,F):
  A=m['A'].tocsc(); n=A.shape[1]; r0=A.shape[0]; rows=[];cols=[];vals=[];rl=[]
  r=r0
  for i,K,Y,ys in F:
    # x_k ≥ 1 − Σ_{y*=1}(1−y) − Σ_{y*=0} y  ⇔  x_k − Σ_{y*=1} y + Σ_{y*=0} y ≥ 1 − |{y*=1}|
    for k in K:
      rows.append(r); cols.append(k); vals.append(1)
      for j,yv in zip(Y,ys): rows.append(r); cols.append(j); vals.append(-1 if yv==1 else 1)
      rl.append(1-sum(ys)); r+=1
  B=sp.csc_matrix((vals,(np.array(rows)-r0,cols)),shape=(r-r0,n))
  mm=dict(m); mm['A']=sp.vstack([A,B]).tocsc(); mm['rl']=np.r_[m['rl'],rl]; mm['ru']=np.r_[m['ru'],np.full(r-r0,np.inf)]
  mm['rn']=list(m['rn'])+[f'AGG{q}' for q in range(r-r0)]; return mm
if __name__=='__main__':
  p=sys.argv[1]; m=read(__import__('os').environ.get('W','.')+'/'+p+'.mps.gz')
  import time; t=time.time(); F=find(m); print(p,'行',len(F),'足す',sum(len(f[1]) for f in F),'秒',round(time.time()-t,2))
  print(collections.Counter(m['rn'][f[0]].split('_')[0] for f in F).most_common(6))
  if F:
    mm=add(m,F); print('LP 元',lp(m,tl=200)[:2],'分けた',lp(mm,tl=300)[:2])
    if len(sys.argv)>2: write(mm,__import__('os').environ.get('W','.')+'/'+p+'_agg.mps'); print('書いた')
