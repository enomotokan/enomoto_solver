"""polcmp.py 種...: 札ごとに 1T の値と、返した整数の組の厳密な最適 (緩め 0) との差を出す"""
import sys; seeds=sys.argv[1:]; sys.argv=['x']; sys.path.insert(0,'/tmp/claude-0/s/690987479085/scratchpad/bf')
from ewlib import *
V=[('前',dict(ENOMOTO_T_DUAL_RANGE_ONESIDED='0',ENOMOTO_T_MIP_POLISH_ROUND='0',ENOMOTO_T_MIP_PAIR_VALUE='0')),('磨きだけ切',dict(ENOMOTO_T_MIP_POLISH_ROUND='0')),('範囲だけ切',dict(ENOMOTO_T_DUAL_RANGE_ONESIDED='0')),('既定',{})]
for s in map(int,seeds):
    lp,x0=gs['gen'](s,True); lo,up,c,it,rows,rl,ru=lp; p=(lo,up,it,c,list(zip(rows,rl,ru))); o=[]
    for n,d in V:
        e={**{q:v for q,v in os.environ.items() if not q.startswith('ENOMOTO_')},'ENOMOTO_MIP_THREADS':'1','OPENBLAS_NUM_THREADS':'1','ENOMOTO_MIP_REL_GAP':'1e-9',**d}
        r=subprocess.run([sys.executable,R+'analysis/midfuzz_20261225/wone2.py','small',str(s)],env=e,capture_output=True,text=True,cwd='/'); q=json.loads([l for l in r.stdout.splitlines() if l.startswith('{')][-1])
        z=fix(p,q['x'],F(0)) if q['x'] else None; o.append((n,q['status'][:7],q['obj'],z if not isinstance(z,float) else f'{q["obj"]-z:+.2e}'))
    print(s,*o,flush=True)
