"""1 回解いて記録する: python3 go.py 出力の名前 腕 種 スレッド 秒 MPS [環境変数=値 ...] → <名前>.jsonl と logs/<名前>_<問題>_<腕>_t<T>_s<種>.log.gz"""
import gzip,json,os,subprocess,sys
from pathlib import Path
D=Path(__file__).resolve().parent; W=D.parents[1]; nm,arm,s,th,tl,f=sys.argv[1:7]; ex=dict(v.split('=',1) for v in sys.argv[7:]); p=Path(f).name.split('.mps')[0]; (D/'logs').mkdir(exist_ok=True)
env={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}|dict(OPENBLAS_NUM_THREADS='1',PYTHONPATH=str(W/'python'),ENOMOTO_MIP_LOG='1',ENOMOTO_T_MIP_SEED=s)|ex
q=subprocess.run([sys.executable,str(W/'analysis/rel240g_20261228/worker.py'),'ours',str(Path(f).resolve()),tl,th,'1e-4'],env=env,capture_output=True,text=True,errors='replace',cwd='/')
r=next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith('{')),dict(status='crash',rc=q.returncode,err=q.stderr[-300:]))
gzip.open(D/'logs'/f'{nm}_{p}_{arm}_t{th}_s{s}.log.gz','wt').write(q.stdout+q.stderr)
L=[l for l in q.stderr.splitlines() if l.startswith('LCGTHREAD: {')]; ca=[json.loads(l[11:].replace('NaN','null').replace('inf','null')).get('closed_at') for l in L]
K=[l for l in q.stderr.splitlines() if l.startswith('KNOWCLOSE')]
open(D/f'{nm}.jsonl','a').write(json.dumps(dict(p=p,arm=arm,seed=int(s),th=int(th),tl=float(tl),env=ex,closed_at=ca,nclause=sum('clauses' in k for k in K),closed=next((k for k in K if 'closed:' in k),None),result=r))+'\n')
print(p,arm,s,r,ca,flush=True)
for k in K[:3]+K[-8:] if os.environ.get('V') else []: print('  ',k[:420])
