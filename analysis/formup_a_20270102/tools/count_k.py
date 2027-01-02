"""隠れたナップサックの行の数え (256 問、HiGHS の前処理の後に足す。丸めの行なし): python3 count_k.py 全体の秒 → $W/w/count_k.jsonl (続きから)"""
from lib import *; import os,sys,json,time,subprocess
W=os.environ['W']; out=f'{W}/w/count_k.jsonl'
if len(sys.argv)>2:
    from knap_vub import main; p=sys.argv[2]; m=hpre(read(f'{W}/all/{p}.mps.gz'),time_limit=60.); r=dict(p=p)
    if len(m['c']): 
        _,q,k,el=main('','-',0,m,0); r.update(rows=k,sec=round(el,2),nnz=[m['A'].nnz,q['A'].nnz])
        if k: a=lp(m,tl=50); b=lp(q,tl=50); r.update(lp0=a[0] if a[1]=='Optimal' else None,lp1=b[0] if b[1]=='Optimal' else None,max=m['sense']!=highspy.ObjSense.kMinimize)
    open(out,'a').write(json.dumps(r)+'\n')
else:
    done={json.loads(l)['p'] for l in open(out)} if os.path.exists(out) else set(); T0=time.time()
    for p in sorted(open(f'{W}/all.txt').read().split(),key=lambda p:os.path.getsize(f'{W}/all/{p}.mps.gz') if os.path.exists(f'{W}/all/{p}.mps.gz') else 1e18):
        if p in done or not os.path.exists(f'{W}/all/{p}.mps.gz'): continue
        if time.time()-T0>float(sys.argv[1]): break
        try: q=subprocess.run([sys.executable,__file__,'0',p],capture_output=True,text=True,timeout=240); e=q.stderr[-200:] if q.returncode else None
        except subprocess.TimeoutExpired: e='timeout'
        if e: open(out,'a').write(json.dumps(dict(p=p,err=e))+'\n')
