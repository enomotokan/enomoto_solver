import sys,gzip,collections,numpy as np
import os; sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'presgap_20270102/tools'))
from lib import *
p=sys.argv[1]; S=''+os.environ.get("W",".")+'/'
m=read(S+p+'.mps.gz'); ix={k:i for i,k in enumerate(m['cn'])}; x=np.zeros(len(ix))
for l in gzip.open(S+p+'.sol.gz','rt'):
    t=l.split()
    if len(t)>=2 and t[0] in ix: x[ix[t[0]]]=float(t[1])
v,st,y,rc,pi=lp(m,tl=100); print(p,'最良',m['c']@x,'LP',v,st)
A=m['A'].tocsc()
G=collections.defaultdict(lambda:[0,0.,0.,None])
for j in np.where(m['c']!=0)[0]:
  k=('B' if m['I'][j] else 'C', A.indptr[j+1]-A.indptr[j], m['ub'][j], round(m['c'][j],1))
  g=G[k]; g[0]+=1; g[1]+=m['c'][j]*y[j]; g[2]+=m['c'][j]*x[j]; g[3]=g[3] or m['cn'][j]
for k,g in sorted(G.items(),key=lambda t:-abs(t[1][2]-t[1][1]))[:20]: print('  ',k,g[0],'LP',round(g[1],1),'最良',round(g[2],1),'差',round(g[2]-g[1],1),g[3])
np.save(S+p+'_y.npy',y); np.save(S+p+'_x.npy',x)
