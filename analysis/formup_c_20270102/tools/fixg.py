import sys,numpy as np,collections
import os; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'presgap_20270102/tools'))
from lib import *
p='dws008-01'; S=''+os.environ.get("W",".")+'/'
m=read(S+p+'.mps.gz'); A=m['A'].tocsc(); x=np.load(S+p+'_x.npy')
I=np.where(m['I']==1)[0]
key=lambda j:(A.indptr[j+1]-A.indptr[j], m['c'][j]!=0)
G=collections.defaultdict(list)
for j in I: G[key(j)].append(j)
for k,v in G.items(): print(k,len(v),m['cn'][v[0]])
def fixlp(js):
  mm=dict(m); mm['lb']=m['lb'].copy(); mm['ub']=m['ub'].copy()
  xr=np.round(x[js]); mm['lb'][js]=xr; mm['ub'][js]=xr
  return lp(mm,tl=100)[:2]
print('none',lp(m,tl=100)[:2])
for k,v in G.items(): print('fix',k,len(v),fixlp(np.array(v)))
print('fix all but 6048',fixlp(np.array([j for k,v in G.items() if len(v)!=6048 for j in v])))
print('fix all int',fixlp(I))
