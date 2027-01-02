"""線の置き換えの数え (元の問題に当てる): python3 chain_cnt.py 問題 → $W/w/ccnt.jsonl"""
from lib import *; from chain_fl import main; import os,sys,json,time
W=os.environ['W']; p=sys.argv[1]; t=time.time(); m=read(f'{W}/all/{p}.mps.gz'); t1=time.time(); r=dict(p=p)
for nm,z in (('元',m),('前処理後',None)):
    if z is None:
        z=hpre(m,time_limit=40.)
        if not z['A'].shape[0]: continue
    t=time.time(); _,q,sub,info=main('','-',z,0); D=dict(sec=round(time.time()-t,2),lines=len(info),rows=sum(i[0] for i in info),size=[z['A'].nnz,q['A'].nnz])
    if sub: a=lp(z,tl=30.); b=lp(q,tl=30.); D.update(lp0=a[0] if a[1]=='Optimal' else None,lp1=b[0] if b[1]=='Optimal' else None)
    r[nm]=D
open(f'{W}/w/ccnt.jsonl','a').write(json.dumps(r,ensure_ascii=False)+'\n'); print(json.dumps(r,ensure_ascii=False),flush=True)
