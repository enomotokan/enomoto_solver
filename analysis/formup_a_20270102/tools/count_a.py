"""芯の緩和の数え (256 問、HiGHS の前処理の後): 費用 0 の整数列 S と、S を含む行を落とした LP の値と大きさ: python3 count_a.py 全体の秒 → $W/w/count_a.jsonl (続きから)"""
from lib import *; from core_drop import drop; import os,sys,json,time,subprocess
W=os.environ['W']; out=f'{W}/w/count_a.jsonl'
if len(sys.argv)>2:
    p=sys.argv[2]; m=hpre(read(f'{W}/all/{p}.mps.gz'),time_limit=60.); r=dict(p=p)
    if len(m['c']):
        q,S,hit=drop(m,m['I']&(m['c']==0)); r.update(nI=int(m['I'].sum()),S=int(S.sum()),m=len(hit),drop=int(hit.sum()))
        if S.any() and not hit.all() and (q['c']!=0).any():
            s=1 if m['sense']==highspy.ObjSense.kMinimize else -1; b=lp(q,tl=40); r.update(lp1=b[0] if b[1]=='Optimal' else None,st=b[1])
            triv=s*q['off']+sum(min(s*c*l,s*c*u) for c,l,u in zip(q['c'],q['lb'],q['ub']) if c)*1; r['triv']=s*triv if abs(triv)<1e20 else None
            if b[1]=='Optimal' and abs(b[0]-(s*triv))>1e-6*max(1,abs(b[0])): a=lp(m,tl=40); r['lp0']=a[0] if a[1]=='Optimal' else None
    open(out,'a').write(json.dumps(r)+'\n')
else:
    done={json.loads(l)['p'] for l in open(out)} if os.path.exists(out) else set(); T0=time.time()
    for p in sorted(open(f'{W}/all.txt').read().split(),key=lambda p:os.path.getsize(f'{W}/all/{p}.mps.gz') if os.path.exists(f'{W}/all/{p}.mps.gz') else 1e18):
        if p in done or not os.path.exists(f'{W}/all/{p}.mps.gz'): continue
        if time.time()-T0>float(sys.argv[1]): break
        try: q=subprocess.run([sys.executable,__file__,'0',p],capture_output=True,text=True,timeout=200); e=q.stderr[-200:] if q.returncode else None
        except subprocess.TimeoutExpired: e='timeout'
        if e: open(out,'a').write(json.dumps(dict(p=p,err=e))+'\n')
