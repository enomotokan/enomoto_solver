import sys; sys.path.insert(0,'.')
from lib import *
import gzip
p,f=sys.argv[1:3]; m=read(f); d={nm:j for j,nm in enumerate(m['cn'])}; x=np.zeros(len(m['c']))
for l in gzip.open(f'../sol/{p}.1.sol.gz','rt'):
    t=l.split()
    if len(t)>=2 and t[0] in d: x[d[t[0]]]=float(t[1])
ax=m['A']@x; print(f,'行',m['A'].shape[0],'目的',m['c']@x,'最大の破れ %.1e'%max((m['rl']-ax).max(),(ax-m['ru']).max()))
