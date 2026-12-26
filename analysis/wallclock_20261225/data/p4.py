# 4T の試作: python3 p4.py <出力> <制限秒> <腕,..> <問題,..|P58>  腕ごとに DYNCOUNT つきで直列に回す
import sys,json,re
A=sys.argv[1:]; W='/tmp/claude-0/s/287748669546/scratchpad/'; M='/home/user/enomoto_solver/'
sys.path[:0]=[M+'analysis/wallclock_20261225',M+'scripts',M+'analysis/cbcimpl_20261029']; sys.argv=['x']
import run_clock as rc, run_miplib_benchmark as rb, probs
from pathlib import Path
o=Path(W+A[0]); o.mkdir(exist_ok=True); tl=int(A[1]); P=list(probs.PROBS) if A[3]=='P58' else A[3].split(',')
F=dict(d={},r=dict(ENOMOTO_MIP_ROLEREST='1'),l=dict(ENOMOTO_MIP_LMSLICE_TK='1'),e=dict(ENOMOTO_MIP_ROLEEV='1'))
K='ROLE_EVERY_SECS ROLE_COOL_SECS ROLE_EVERY_SHADOW ROLE_COOL_SHADOW ROLE_SHADOW_LATE ROLE_RES ROLE_ENTRY LMSLICE LMSLICE_LP LP_WALL'.split()
with open(W+A[0]+'.jsonl','a') as f:
    for i,p in enumerate(P):
        arms=A[2].split(','); arms=arms[i%len(arms):]+arms[:i%len(arms)]
        for a in arms:
            s=a[1:] or '1'; g=rc.run(p,'1',o,Path(W+'proto'),Path(W+'clkshim.so'),tl+60,tl,rb,dict(_tag=f'_{a}',ENOMOTO_MIP_DYNCOUNT='1',ENOMOTO_T_MIP_SEED=s,**F[a[0]]),'4')
            L=rc.read(g); j=next((json.loads(l) for l in L if l.startswith('{"status')),{}); h={}
            for l in L:
                m=re.search(r'DYNPRE (\{.*\})',l)
                if m:
                    for k,v in json.loads(m[1]).items():
                        if k[2:] in K: h[k]=[max(x,y) if q==4 else x+y for q,(x,y) in enumerate(zip(h.get(k,[0]*5),v))]
            r=dict(p=p,arm=a,status=j.get('status'),time=j.get('time'),nodes=j.get('nodes'),obj=j.get('objective'),h=h)
            f.write(json.dumps(r)+'\n'); f.flush(); print(p,a,r['status'],round(r['time'] or 0,1),r['nodes'],r['obj'],{k:v for k,v in h.items()},flush=True)
