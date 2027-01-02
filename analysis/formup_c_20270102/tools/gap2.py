# LP 解と公開の最良解を、目的の列の名前の頭ごとに分ける。作業所は環境変数 W (問題.mps.gz と 問題.sol.gz)
# 元の問題の LP 解と公開の最良解: 目的の列の名前の頭ごとの差、破れの大きい列
import os,sys,gzip,re,collections; from pathlib import Path; sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'presgap_20270102/tools'))
from lib import *
p=sys.argv[1]; S=os.environ.get('W', '.') + '/'
m=read(S+p+'.mps.gz'); ix={k:i for i,k in enumerate(m['cn'])}; x=np.zeros(len(ix))
for l in gzip.open(S+p+'.sol.gz','rt'):
    t=l.split()
    if len(t)>=2 and t[0] in ix: x[ix[t[0]]]=float(t[1])
v,st,y,rc,pi=lp(m,tl=60); print(p,'最良',m['c']@x,'LP',v,st)
G=collections.defaultdict(lambda:[0,0.,0.])
key=(lambda s:re.split(r'[_(\d]',s)[0]) if len(sys.argv)<3 else (lambda s:re.match(sys.argv[2],s).group(0) if re.match(sys.argv[2],s) else s[:2])
for j in np.where(m['c']!=0)[0]: g=G[key(m['cn'][j])+('B' if m['I'][j] else 'C')]; g[0]+=1; g[1]+=m['c'][j]*y[j]; g[2]+=m['c'][j]*x[j]
for k,g in sorted(G.items(),key=lambda t:-abs(t[1][2]-t[1][1]))[:14]: print('  ',k,g[0],'LP',round(g[1],2),'最良',round(g[2],2),'差',round(g[2]-g[1],2))
