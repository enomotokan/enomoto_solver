"""P58 を 1T・300 秒で解き (4 本並列、秒は比べない)、SUBFIX の直しが効いた (矛盾の後の同じ段で終えた) 回数を数える"""
import json,os,re,subprocess,sys,gzip
from concurrent.futures import ThreadPoolExecutor
S='/tmp/claude-0/s/096189777443/scratchpad'; R='/home/user/enomoto_solver'; O=S+'/why/p58fire.jsonl'
s=sys.argv[1]; ps=open(S+'/why/p58.txt').read().split()
done={(r['problem'],r['seed']) for r in map(json.loads,open(O))} if os.path.exists(O) else set()
os.makedirs(S+'/why/sflog',exist_ok=True)
def run(p):
    if (p,s) in done: return
    env={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}
    env.update(OPENBLAS_NUM_THREADS='1',PYTHONPATH=S+'/pksfn',ENOMOTO_T_MIP_SEED=s,ENOMOTO_MIP_LOG='1')
    r=subprocess.run([sys.executable,R+'/scripts/run_miplib_benchmark.py','--worker-ours',f'{R}/.miplib_cache/{p}.mps','--time-limit','300','--threads','1'],env=env,capture_output=True,text=True,cwd='/',errors='replace')
    d=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith('{')),{'status':'crash'})
    f=[l for l in r.stderr.splitlines() if 'again after a conflict' in l]
    gzip.open(f'{S}/why/sflog/{p}_s{s}.log.gz','wt').write('\n'.join(l for l in r.stderr.splitlines() if 'SUBFIX' in l))
    open(O,'a').write(json.dumps(dict(problem=p,seed=s,fire=len(f),lines=f[:5],status=d['status'],time=d.get('time'),nodes=d.get('nodes')))+'\n')
with ThreadPoolExecutor(4) as ex: list(ex.map(run,ps))
