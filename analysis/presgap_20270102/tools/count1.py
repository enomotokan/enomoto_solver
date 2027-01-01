"""1 問を数える: python count1.py <MPS> <出力 jsonl> [書き出す場所]。HiGHS の前処理 (試し固定を含む、60 秒まで) の後の問題で、3 つの手の当たりと根の LP"""
import sys, json, os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from onemerge import *
p=os.path.basename(sys.argv[1]).split('.mps')[0]; t=time.time(); r=dict(p=p)
m=read(sys.argv[1]); g=hpre(m,time_limit=60.); r.update(size=[*g['A'].shape,int(g['A'].nnz)],tpre=round(time.time()-t,2))
if g['A'].shape[1]:
    t=time.time(); new=[]; C=cliques(g,new=new); r['tclq']=round(time.time()-t,2)
    for nm,f in (('D',lambda: merge(g,C,True)),('B',lambda: merge(g,C,False)),('T',lambda: nodes(g,C)),('X',lambda: xfer(g,new))):
        t=time.time(); q,s=f(); s['t']=round(time.time()-t,2); r[nm]=s
        if s['gone'] or s.get('rows'):
            if 'lp0' not in r: r['lp0']=lp(g,tl=60.)[:2]
            s['lp']=lp(q,tl=60.)[:2]; s['size']=[*q['A'].shape,int(q['A'].nnz)]
            if len(sys.argv)>3: write(q,f'{sys.argv[3]}/{p}.{nm}.mps')
open(sys.argv[2],'a').write(json.dumps(r,default=float)+'\n'); print(json.dumps(r,default=float))
