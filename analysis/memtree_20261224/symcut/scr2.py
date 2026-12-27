"""SYMCUT・SYMFIXW が既定の設定のまま働く問題を探す (根で止める)。python3 scr.py 出力 スレッド 種 KEY=VAL,.. 問題.."""
import sys,os,re,json,subprocess
out,th,seed,kv=sys.argv[1:5]; done={r['p'] for r in map(json.loads,open(out))} if os.path.exists(out) else set()
for p in sys.argv[5:]:
    if p in done: continue
    f=next((x for x in (f'/home/user/enomoto_solver/.miplib_cache/{p}.mps',f'/home/user/miplib_dl/{p}.mps') if os.path.exists(x)),None)
    if not f: print('ない',p); continue
    env={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}
    env.update(OPENBLAS_NUM_THREADS='1',PYTHONHASHSEED='0',PYTHONPATH='/home/user/es_ab/st3/python',ENOMOTO_T_MIP_SEED=seed,ENOMOTO_MIP_LOG='1',ENOMOTO_MIP_SYMCUT='1t',ENOMOTO_MIP_SYMFIXW='1')
    for q in filter(None,kv.split(',')): a,b=q.split('=',1); env[a]=b
    r=subprocess.run([sys.executable,'/home/user/enomoto_solver/scripts/run_miplib_benchmark.py','--worker-ours',f,'--time-limit','150','--threads',th],env=env,capture_output=True,text=True,cwd='/'); t=r.stderr
    d=dict(p=p,th=th,seed=seed,rst=len(re.findall(r'MIP: restart \d+ \(',t)),keeps=re.findall(r'after the restart keeps (\d+) of (\d+)',t),cut=re.findall(r'SYMCUT: restart \d+: (\d+) generators hold in the rows, (\d+) .*?\(of (\d+)',t),fixw=re.findall(r'SYMFIXW: restart \d+: (\d+) bounds.*?(\d+) generators, (\d+) crossed',t),of='orbital fixing with' in t,nodes=[int(x) for x in re.findall(r'pseudocost observations.*?nodes (\d+)',t)],res=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith('{')),{}))
    open(out,'a').write(json.dumps(d)+'\n')
