import sys,numpy as np,collections
import sys; sys.path.insert(0,str(__import__('pathlib').Path(__file__).parent))
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'presgap_20270102/tools'))
from lib import *; import mscale
def implint(m):
  A=m['A'].tocsr(); I=m['I'].copy().astype(int); ch=True
  while ch:
    ch=False
    for i in range(A.shape[0]):
      if m['rl'][i]!=m['ru'][i] or not np.isclose(m['rl'][i],round(m['rl'][i])): continue
      s,e=A.indptr[i],A.indptr[i+1]; cs=A.indices[s:e]; d=A.data[s:e]
      nc=cs[I[cs]==0]
      if len(nc)!=1: continue
      k=np.where(cs==nc[0])[0][0]
      if abs(abs(d[k])-1)>1e-12: continue
      o=np.delete(d,k)
      if np.allclose(o,np.round(o)): I[nc[0]]=1; ch=True
  return I
p=sys.argv[1]; m=read(__import__('os').environ.get('W','.')+'/'+p+'.mps.gz')
I2=implint(m); print('整数の値になる連続の列',int(I2.sum()-m['I'].sum()))
# 無限の境界の整数は範囲を出せないので、s 側だけ有限が要る (L 側は無限でよい)
mm=dict(m); mm['I']=I2
F=mscale.find(mm); print('行',len(F),collections.Counter(len(f[1]) for f in F).most_common(5))
m2=mscale.add(m,F); print('LP 元',lp(m,tl=300)[:2],'足した',lp(m2,tl=300)[:2])
write(m2,__import__('os').environ.get('W','.')+'/'+p+'_ms.mps'); print('書いた')
