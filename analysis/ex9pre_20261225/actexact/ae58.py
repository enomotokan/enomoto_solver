"""P58 を 1T・300 秒・種 1 で最後まで解き、補償を省く形の切・入で状態・ノード数・目的値を比べる (4 本並列、秒は目安)"""
import json,os,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
S='/tmp/claude-0/s/096189777443/scratchpad'; R='/home/user/enomoto_solver'; O=S+'/ae58.jsonl'
ps=open(S+'/why/p58.txt').read().split()
done={(r['problem'],r['arm']) for r in map(json.loads,open(O))} if os.path.exists(O) else set()
def run(j):
    p,a=j
    if j in done: return
    env={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}
    env.update(OPENBLAS_NUM_THREADS='1',PYTHONPATH=S+'/pkae2',ENOMOTO_T_MIP_SEED='1',ENOMOTO_MIP_ACTEXACT=a)
    r=subprocess.run([sys.executable,R+'/scripts/run_miplib_benchmark.py','--worker-ours',f'{R}/.miplib_cache/{p}.mps','--time-limit','300','--threads','1'],env=env,capture_output=True,text=True,cwd='/',errors='replace')
    d=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith('{')),{'status':'crash'})
    open(O,'a').write(json.dumps(dict(problem=p,arm=a,**d))+'\n')
with ThreadPoolExecutor(4) as ex: list(ex.map(run,[(p,a) for p in ps for a in '01']))
R={}
for r in map(json.loads,open(O)): R[r['problem'],r['arm']]=r
g=lambda r:(r['status'],r.get('nodes'),r.get('objective'))
both=[p for p in ps if R[p,'0']['status']==R[p,'1']['status']=='optimal']
print('両方解けた',len(both),'道筋が違う',[(p,g(R[p,'0']),g(R[p,'1'])) for p in both if g(R[p,'0'])!=g(R[p,'1'])])
print('片方・両方とも解けない',[(p,g(R[p,'0']),g(R[p,'1'])) for p in ps if p not in both])
import math; v=[math.log((R[p,'1']['time']+1)/(R[p,'0']['time']+1)) for p in both]; print('秒の比 (秒+1、並列の目安)',round(math.exp(sum(v)/len(v)),3))
