"""環境変数を付けた走 (診断・初めの解): python3 runx.py 秒 種 札=MPS [ENOMOTO_X=値 ...] → ../runx.jsonl と ../logs/。形は run.py と同じ (4T)"""
import atexit,gzip,json,os,subprocess,sys
from pathlib import Path
D=Path(__file__).resolve().parents[1]; W=D.parents[1]; tl,s,a=sys.argv[1:4]; ex=dict(v.split('=',1) for v in sys.argv[4:]); t,f=a.split('=',1); MK=W/'.git/measuring'; MK.write_text(f'pid {os.getpid()}\nwhat formup_b runx\n'); atexit.register(lambda: MK.unlink(missing_ok=True))
env={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}|dict(OPENBLAS_NUM_THREADS='1',PYTHONPATH=str(W/'python'),ENOMOTO_MIP_LOG='1',ENOMOTO_T_MIP_SEED=s)|ex
q=subprocess.run([sys.executable,str(W/'analysis/rel240g_20261228/worker.py'),'ours',f,tl,'4','1e-4'],env=env,capture_output=True,text=True,errors='replace',cwd='/'); r=next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith('{')),dict(status='crash',err=q.stderr[-300:]))
gzip.open(D/'logs'/f"{t.replace(':','_')}_s{s}.log.gz",'wt').write(q.stdout+q.stderr); open(D/'runx.jsonl','a').write(json.dumps(dict(tag=t,seed=int(s),tl=float(tl),env={k:os.path.basename(v) for k,v in ex.items()},result=r))+'\n'); print(t,s,r,flush=True)
for l in q.stderr.splitlines():
    if l.startswith(('KNOWSCOPE','MIP_START_FILE')): print(l[:900])
