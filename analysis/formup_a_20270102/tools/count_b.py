"""手 B (近くの行の LP での試し固定) の数え。HiGHS の前処理の後の問題に当てる: python3 count_b.py 1問の秒 全体の秒 → $W/w/count_b.jsonl (続きから)。根の LP は固定の前後 (HiGHS、60 秒まで、前処理あり) を、固定が出た問題だけで測る"""
from lib import *; import os,sys,json,time,subprocess
W=os.environ['W']; out=f'{W}/w/count_b.jsonl'; done={json.loads(l)['p'] for l in open(out)} if os.path.exists(out) else set(); T0=time.time()
if len(sys.argv)>3:
    from lpfix import main; p=sys.argv[3]; f=f'{W}/all/{p}.mps.gz'; m,fix,el=main(f,'-',20000,float(sys.argv[1]),6,0,1); s=m['sense']==highspy.ObjSense.kMinimize; nq=int(((m['c']!=0)&m['I']&(m['lb']==0)&(m['ub']==1)).sum()); r=dict(p=p,nq=nq,fix=len(fix),sec=round(el,1),full=el<float(sys.argv[1]))
    if fix:
        a=lp(m,tl=60); q=dict(m,lb=m['lb'].copy(),ub=m['ub'].copy()); 
        for j,v in fix.items(): q['lb'][j]=q['ub'][j]=v
        b=lp(q,tl=60); r.update(lp0=a[0] if a[1]=='Optimal' else None,lp1=b[0] if b[1]=='Optimal' else None,ex=[m['cn'][j] for j in list(fix)[:4]])
    open(out,'a').write(json.dumps(r)+'\n'); print(r,flush=True)
else:
    for p in sorted(open(f'{W}/all.txt').read().split(),key=lambda p:os.path.getsize(f'{W}/all/{p}.mps.gz') if os.path.exists(f'{W}/all/{p}.mps.gz') else 1e18):
        if p in done or not os.path.exists(f'{W}/all/{p}.mps.gz'): continue
        if time.time()-T0>float(sys.argv[2]): break
        try: q=subprocess.run([sys.executable,__file__,sys.argv[1],'0',p],capture_output=True,text=True,timeout=float(sys.argv[1])+220); e=q.stderr[-200:] if q.returncode else None
        except subprocess.TimeoutExpired: e='timeout'
        if e: open(out,'a').write(json.dumps(dict(p=p,err=e))+'\n')
