"""手を 1 つずつ元の問題に当て、当方の前処理に渡す形を書き出す: python onehand.py <元の MPS の場所> <work の場所>"""
import sys, os, json, pickle
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from onemerge import *
I,W=sys.argv[1:3]
m=read(f'{I}/neos-2746589-doon.mps'); print('doon 元',stat(m),'整数の上限が無限',int((m['I']&(m['ub']>=INF)).sum()),'0-1 でない整数の境界',collections.Counter(zip(m['lb'][m['I']&(m['ub']>1)],m['ub'][m['I']&(m['ub']>1)])).most_common(4),flush=True)
t=time.time(); new=[]; C=cliques(m,new=new); print('クリーク',len(C[0]),'写した',len(new),round(time.time()-t,2)); q,s=merge(m,C,True); print('1 本化',s,stat(q),flush=True); write(q,f'{W}/doon_o1.mps')
q,s=xfer(m,new); print('写したクリークだけ',s); write(q,f'{W}/doon_ox.mps')
h=pickle.load(open(f'{W}/doon_h.pkl','rb')); N={n:i for i,n in enumerate(m['cn'])}; Z=[N[h['cn'][j]] for j in json.load(open(f'{W}/sh.json'))]; q=dict(m); q['ub']=m['ub'].copy(); q['ub'][Z]=0; print('304 本の固定',len(Z)); write(q,f'{W}/doon_o304.mps')
m=read(f'{I}/neos-3555904-turama.mps'); C=cliques(m); q,s=nodes(m,C); print('turama 点の分け',stat(m),s,stat(q)); write(q,f'{W}/turama_oT.mps')
