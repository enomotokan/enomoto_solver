"""1 走を解いてログを残す: run.py <版の置き場> <問題> <種> <腕 (ENOMOTO_MIP_PAIRROW の値)> <スレッド> <秒> <結果 jsonl>。済みの組は飛ばす"""
import gzip,json,os,subprocess,sys
from pathlib import Path
V,p,s,a,t,tl,out=sys.argv[1:8]; R='/home/user/enomoto_solver'; D=Path(out).parent/('logs9' if Path(out).name=='res9.jsonl' else 'logs'); D.mkdir(exist_ok=True)
if os.path.exists(out) and any((r['problem'],r['seed'],r['arm'],r['threads'])==(p,s,a,t) for r in map(json.loads,open(out))): sys.exit()
env={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}
env.update(OPENBLAS_NUM_THREADS='1',PYTHONPATH=V,ENOMOTO_T_MIP_SEED=s,ENOMOTO_MIP_LOG='1',ENOMOTO_MIP_PAIRROW=a)
r=subprocess.run([sys.executable,R+'/scripts/run_miplib_benchmark.py','--worker-ours',f'{R}/.miplib_cache/{p}.mps','--time-limit',tl,'--threads',t],env=env,capture_output=True,text=True,cwd='/',errors='replace')
gzip.open(D/f'{p}_{a}_t{t}_s{s}.log.gz','wt').write(r.stderr)
d=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith('{')),{'status':'crash'})
open(out,'a').write(json.dumps(dict(problem=p,seed=s,arm=a,threads=t,**d))+'\n')
