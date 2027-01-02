"""前処理の後の問題 (ENOMOTO_MIP_FORMUP_DUMP の MPS) と、それに rowblk.py で行を足した MPS から、ENOMOTO_MIP_FORMUP_ROWS のファイルを作る: python3 mkrows.py 元.mps 足した.mps 見出しのファイル 出力 [実行可能解.npy ...]
列の並びは両方の MPS で同じ (名前で確かめる)。足した行は終わりの行で、形は g·x >= b だけ。実行可能解があれば、行の破れを見る (破れたら止める)"""
from lib import *
import sys
a,b=read(sys.argv[1]),read(sys.argv[2]); m=a['A'].shape[0]; assert a['cn']==b['cn'] and abs(a['A']-b['A'].tocsr()[:m].tocsc()).max()<1e-12
E=b['A'].tocsr()[m:]; L=b['rl'][m:]; assert np.isfinite(L).all() and (b['ru'][m:]>=INF).all()
for f in sys.argv[5:]:
    x=np.load(f); ax=a['A']@x; v=max((a['rl']-ax).max(),(ax-a['ru']).max(),(a['lb']-x).max(),(x-a['ub']).max(),abs(x-np.round(x))[a['I']].max()); w=((L-E@x)/np.maximum(1,np.maximum(abs(L),abs(E).max(axis=1).toarray().ravel()))).max()
    print(f,'目的',float(a['c']@x)+a.get('off',0.),'元の行の破れ %.1e 足した行の破れ %.1e'%(v,w)); assert v<1e-5 and w<1e-5
with open(sys.argv[4],'w') as f:
    f.write(open(sys.argv[3]).read().strip()+'\n')
    for i in range(E.shape[0]): r=E[i]; f.write(repr(float(L[i]))+' '+' '.join(f'{j}:{float(v)!r}' for j,v in zip(r.indices,r.data))+'\n')
print('行',E.shape[0],'非零',E.nnz)
