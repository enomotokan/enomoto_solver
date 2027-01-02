# 行の型ごとに例を LP 値と最良解の値つきで出す: python3 rows.py 問題 型の数 [列名 ...]。作業所は環境変数 W
# 行の型ごとに例を、LP 値と最良解の値つきで出す
import os,sys,gzip,collections; from pathlib import Path; sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'presgap_20270102/tools'))
from lib import *
S=os.environ.get('W', '.') + '/'; p=sys.argv[1]; m=read(S+p+'.mps.gz'); A=m['A'].tocsr(); AC=m['A']; cn=m['cn']; ix={k:i for i,k in enumerate(cn)}; x=np.zeros(len(ix))
for l in gzip.open(S+p+'.sol.gz','rt'):
    t=l.split()
    if len(t)>=2 and t[0] in ix: x[ix[t[0]]]=float(t[1])
v,st,y,rc,pi=lp(m,tl=40)
B=m['I']&(m['ub']<=1)&(m['lb']>=0)
def sg(i):
    s,e=A.indptr[i:i+2]; c=collections.Counter((('b' if B[j] else 'i' if m['I'][j] else 'c')+('+' if v>0 else '-')) for j,v in zip(A.indices[s:e],A.data[s:e])); return tuple(sorted((k,n if n<4 else '4+' if n<20 else '20+') for k,n in c.items())),('=' if m['rl'][i]==m['ru'][i] else 'L' if m['rl'][i]==-INF else 'G' if m['ru'][i]==INF else 'R')
def rs(i,k=12):
    s,e=A.indptr[i:i+2]; return f"{m['rn'][i]} [{m['rl'][i]:g},{m['ru'][i]:g}] n={e-s} "+' '.join(f"{v:+.5g}{cn[j]}({y[j]:.3g}|{x[j]:.3g})" for j,v in list(zip(A.indices[s:e],A.data[s:e]))[:k])
G=collections.defaultdict(list)
for i in range(A.shape[0]): G[sg(i)].append(i)
for k,v in sorted(G.items(),key=lambda t:-len(t[1]))[:int(sys.argv[2])]: print(len(v),k); [print('    ',rs(i)) for i in v[:2]]
K=collections.defaultdict(list)
for j in range(len(cn)): K[('b' if B[j] else 'i' if m['I'][j] else 'c',m['c'][j]!=0,float(m['lb'][j]),float(m['ub'][j]),int(AC.indptr[j+1]-AC.indptr[j]))].append(j)
for k,v in sorted(K.items(),key=lambda t:-len(t[1]))[:14]: print(k,len(v),cn[v[0]],cn[v[-1]])
for a in sys.argv[3:]:
    j=ix[a]; print('##',a,'c',m['c'][j],'範囲',m['lb'][j],m['ub'][j],'LP',y[j],'最良',x[j]); [print('   ',rs(i)) for i in AC.indices[AC.indptr[j]:AC.indptr[j+1]][:12]]
if len(sys.argv)==3:
    for j in np.where(m['c']!=0)[0][:4]: print('## 目的',cn[j],m['c'][j],y[j],x[j]); [print('   ',rs(i,20)) for i in AC.indices[AC.indptr[j]:AC.indptr[j+1]][:4]]
