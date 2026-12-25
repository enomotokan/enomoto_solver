# 使い方: lcgdelay.py 版 出力 秒 問題...: 4T で解き、LCG の専用スレッドが閉じた時刻と戻った時刻の差を記す
import json,os,re,subprocess,sys
S='/tmp/claude-0/s/646460386404/scratchpad/'; W='/home/user/enomoto_solver/'
v,out,tl=sys.argv[1:4]
for p in sys.argv[4:]:
    f=W+f'.miplib_cache/{p}.mps'
    if not os.path.exists(f): f=f'/home/user/miplib_dl/{p}.mps'
    if not os.path.exists(f): print('ない',p); continue
    env={k:x for k,x in os.environ.items() if not k.startswith('ENOMOTO_')}; env.update(PYTHONPATH=f'/home/user/es_ab/{v}/python',OPENBLAS_NUM_THREADS='1',ENOMOTO_T_MIP_SEED='1',ENOMOTO_MIP_LOG='1')
    r=subprocess.run([sys.executable,W+'scripts/run_miplib_benchmark.py','--worker-ours',f,'--time-limit',tl,'--threads','4'],env=env,capture_output=True,text=True)
    d=next((json.loads(l) for l in reversed(r.stdout.strip().splitlines()) if l.startswith('{')),{'status':'crash'})
    cl=re.findall(r'"closed_at": ([\d.]+|null)',r.stderr); at=re.findall(r'LCGTHREAD: closed at (.*?) \(([\d.]+)s\)',r.stderr)
    open(out,'a').write(json.dumps(dict(p=p,v=v,status=d.get('status'),obj=d.get('objective'),t=d.get('time'),closed=cl,at=at))+'\n')
print('DELAYDONE')
