import sys,numpy as np,gzip
import sys; sys.path.insert(0,str(__import__('pathlib').Path(__file__).parent))
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'presgap_20270102/tools'))
from lib import *
p='neos-3656078-kumeu'; m=read(__import__('os').environ.get('W','.')+'/'+p+'.mps.gz'); R=m['A'].tocsr(); A=m['A'].tocsc(); rn=m['rn']; cn=m['cn']; ix={k:i for i,k in enumerate(cn)}; ri={k:i for i,k in enumerate(rn)}
x=np.zeros(len(cn))
for l in gzip.open(__import__('os').environ.get('W','.')+'/'+p+'.sol.gz','rt'):
  t=l.split()
  if len(t)>=2 and t[0] in ix: x[ix[t[0]]]=float(t[1])
def c(j): return f"{cn[j]}[{m['lb'][j]:g},{m['ub'][j]:g}{'I' if m['I'][j] else 'C'} x={x[j]:g}]"
def pr(i,lim=10):
  s,e=R.indptr[i],R.indptr[i+1]
  print(' ',rn[i], m['rl'][i],'<=', ' + '.join(f"{R.data[k]:g}*{c(R.indices[k])}" for k in range(s,min(e,s+lim)))+(' ...' if e-s>lim else ''), '<=',m['ru'][i],'n',e-s)
for name in sys.argv[1:]:
  j=ix[name]; print('==',c(j))
  for k in range(A.indptr[j],A.indptr[j+1]): pr(A.indices[k])
