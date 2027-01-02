import json,re,sys
S=__file__.rsplit('/',2)[0]+'/'
sol={}
for l in open(S+'../coll2017_20261219/raw/miplib2017-v38.solu'):
    t=l.split()
    if len(t)>2 and t[0] in('=opt=','=best='): sol[t[1]]=float(t[2])
R=[json.loads(l) for l in open(sys.argv[1] if len(sys.argv)>1 else S+'probecount.jsonl')]
from collections import Counter
print(len(R),Counter(r['st'] for r in R))
H=[r for r in R if r['st']=='ok' and (r['rhit'] or r['chit'])]; print('締まった',len(H),'LP が上がった',sum(not r['back'] for r in H))
for r in sorted(H,key=lambda r:r['back']):
    o=sol.get(r['p']); g=None
    if o is not None and abs(o-r['z0'])>1e-6*(1+abs(o)): g=100*(r['z1']-r['z0'])/(o-r['z0'])
    if not r['back']: print(r['p'],'行',r['rhit'],'列',r['chit'],r['kinds'],r['z0'],'->',r['z1'],'最適',o,'隙間%',g and round(g,1),'秒',r['s'],'試しtick %.1e'%r['tpr'])
