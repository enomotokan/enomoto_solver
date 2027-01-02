"""1 問を数える: python count1.py <MPS> <出力 jsonl> [書き出す場所]。HiGHS の前処理 (試し固定を含む、30 秒まで) の後の問題で、手の当たりと根の LP。
D: 0-1 でない式 f の大 M の 1 本化 (D0 は行そのもののクリークだけ、D は等式ごしの写しと入れ替えも使う)、B: f が 0-1 の和のとき、T: 「0 か 2」の点、X: 写しと入れ替えの新しいクリークを行で足す、H: しきい値の行"""
import sys, json, os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from onemerge import *
p=os.path.basename(sys.argv[1]).split('.mps')[0]; t=time.time(); r=dict(p=p)
m=read(sys.argv[1]); g=hpre(m,time_limit=30.); r.update(size=[*g['A'].shape,int(g['A'].nnz)],tpre=round(time.time()-t,2)); r['sense']=int(m['sense']); n0=g['A'].nnz
if g['A'].shape[1]:
    t=time.time(); new=[]; C=cliques(g,tl=10,new=new); r['tclq']=round(time.time()-t,2); k0=len(C[0])-len(new)
    C0=(C[0][:k0],C[1][:k0],collections.defaultdict(set,{f:{k for k in v if k<k0} for f,v in C[2].items()})); d0=merge(g,C0,True)[1]; r['D0']=d0
    t=time.time(); sw=swap(g,C); r['swap']=dict(new=len(new),new3=sum(len(c)>2 for c in new),sw=len(sw),t=round(time.time()-t,2)); H=[None]
    def D(): z=merge(g,C,True); H[0]=merge.G; return z
    for nm,f in (('D',D),('B',lambda: merge(g,C,False)),('T',lambda: nodes(g,C)),('H',lambda: thresh(g,C,H[0])),('X',lambda: xfer(g,new+sw))):
        t=time.time(); q,s=f(); s['t']=round(time.time()-t,2); r[nm]=s
        if s['gone'] or s.get('rows'):
            if 'lp0' not in r: t=time.time(); r['lp0']=lp(g,tl=25.)[:2]; r['tlp']=round(time.time()-t,2)
            s['size']=[*q['A'].shape,int(q['A'].nnz)]
            if r['lp0'][1]=='Optimal' and len(q['rl'])<200000: s['lp']=lp(q,tl=25.)[:2]
            if len(sys.argv)>3: write(q,f'{sys.argv[3]}/{p}.{nm}.mps')
open(sys.argv[2],'a').write(json.dumps(r,default=float)+'\n'); print(json.dumps(r,default=float))
