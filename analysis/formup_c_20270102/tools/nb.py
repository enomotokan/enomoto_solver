import sys,numpy as np
import os; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'presgap_20270102/tools'))
from lib import *
p=sys.argv[1]; S=''+os.environ.get("W",".")+'/'
m=read(S+p+'.mps.gz'); A=m['A'].tocsc(); R=A.tocsr(); cn=m['cn']; ix={k:i for i,k in enumerate(cn)}
x=np.load(S+p+'_x.npy'); y=np.load(S+p+'_y.npy')
def col(j):
  return f"{cn[j]}[{'B' if m['I'][j] else 'C'} {m['lb'][j]:g},{m['ub'][j]:g} c={m['c'][j]:g} x={x[j]:g} y={y[j]:.3g}]"
def row(i,lim=12):
  s,e=R.indptr[i],R.indptr[i+1]
  t=' + '.join(f"{R.data[k]:g}*{col(R.indices[k])}" for k in range(s,min(e,s+lim)))
  return f"{m['rn'][i]}: {m['rl'][i]:g} <= {t}{' ...' if e-s>lim else ''} <= {m['ru'][i]:g}  (n={e-s})"
for name in sys.argv[2:]:
  j=ix[name]; print('==',col(j))
  for k in range(A.indptr[j],A.indptr[j+1]): print('  ',row(A.indices[k]))
