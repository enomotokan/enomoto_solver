"""DROPFIXED_CARRY で列が落ちる問題を数える。python3 dcscr.py 出力 スレッド 種 問題.."""
import sys,os,re,json,subprocess
out,th,seed=sys.argv[1:4]
for p in sys.argv[4:]:
    f=next((x for x in (f'/home/user/enomoto_solver/.miplib_cache/{p}.mps',f'/home/user/miplib_dl/{p}.mps') if os.path.exists(x)),None)
    if not f: print('ない',p); continue
    env={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}
    env.update(OPENBLAS_NUM_THREADS='1',PYTHONHASHSEED='0',PYTHONPATH='/home/user/es_ab/st4/python',ENOMOTO_T_MIP_SEED=seed,ENOMOTO_MIP_LOG='1',ENOMOTO_MIP_DROPFIXED_CARRY='1')
    r=subprocess.run([sys.executable,'/home/user/enomoto_solver/scripts/run_miplib_benchmark.py','--worker-ours',f,'--time-limit','200','--threads',th],env=env,capture_output=True,text=True,cwd='/'); t=r.stderr
    d=dict(p=p,rst=len(re.findall(r'MIP: restart \d+ \(',t)),drop=re.findall(r'MIP: RESTART_DROP_FIXED[^\n]*',t),at=re.findall(r'MIP: restart \d+ \([^\n]*',t),res=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith('{')),{}))
    open(out,'a').write(json.dumps(d,ensure_ascii=False)+'\n')
