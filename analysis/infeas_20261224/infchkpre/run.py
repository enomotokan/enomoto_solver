"""「実行不能」をいつも元の行で確かめる手間: chk.py 出力 版 スレッド 腕,...  (同じ問題の腕を続けて直列に)"""
import json,os,re,subprocess,sys,time
from pathlib import Path
S='/tmp/claude-0/s/879952414304/scratchpad/'; W='/home/user/es_mg'; sys.path.insert(0,W+'/scripts')
import run_miplib_benchmark as rb
A='/home/user/enomoto_solver/analysis/infeas_20261224/'
P=list(dict.fromkeys(j[0] for j in json.load(open(A+'jobs_inf_t1.json'))+json.load(open(A+'jobs_inf_slow_t1.json'))))
C={'ENOMOTO_MIP_CUTINF':'1','ENOMOTO_MIP_INFCHK_NOHEUR':'1'}; R={'ENOMOTO_T_MIP_INFCHK_RANGE':'1'}
R={'ENOMOTO_T_MIP_INFCHK_PRE':'0'}
ARMS={'n':R,'d':{},'cn':{**R,**C},'c':C}
P=['stein9inf', 'flugplinf', 'enlight4', 'stein15inf', 'g503inf', 'enlight9', 'enlight11', 'stein45inf', 'neos859080', 'mod008inf', 'neos-2626858-aoos', 'neos-2656603-coxs', 'fhnw-binpack4-4', 'fhnw-binpack4-18', 'misc05inf', 'dell', 'no-ip-64999', 'no-ip-65059', 'misc04inf', 'neos-3135526-osun', 'bnatt500', 'neos-952987', 'supportcase29', 'neos-3218348-suir', 'maritime-jg3d9']
out,v,t,arms=sys.argv[1],sys.argv[2],sys.argv[3],sys.argv[4].split(',')
done={(j['p'],j['arm']) for j in map(json.loads,open(out))} if os.path.exists(out) else set()
for p in P:
    skip=False
    for a in arms:
        if (p,a) in done or skip: continue
        e={k:x for k,x in os.environ.items() if not k.startswith('ENOMOTO_')}
        e.update(PYTHONPATH=S+v+'/python',OPENBLAS_NUM_THREADS='1',ENOMOTO_T_MIP_SEED='1',ENOMOTO_MIP_LOG='1',**ARMS[a])
        m=rb.fetch(p,Path('/home/user/enomoto_solver/.miplib_cache')) if not p.endswith('.mps') else p
        t0=time.time()
        try: r=subprocess.run([sys.executable,W+'/scripts/run_miplib_benchmark.py','--worker-ours',str(m),'--time-limit','120','--threads',t],env=e,capture_output=True,text=True,errors='replace',timeout=400,cwd='/')
        except subprocess.TimeoutExpired: print(p,a,'止まらない'); continue
        d=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith('{')),{'status':'crash'})
        k=re.search(r'MIP: INFCHK: .*\(([\d.]+)s\)',r.stderr)
        o=dict(p=p,arm=a,t=t,status=d.get('status'),time=d.get('time'),nodes=d.get('nodes'),chk=float(k[1]) if k else None,prei='Presolve: the problem is infeasible' in r.stderr)
        open(out,'a').write(json.dumps(o)+'\n'); print(o,flush=True)
        if a==arms[0] and o['status']!='infeasible': skip=True   # 既定で証明できない問題では何も変わらない
print('CHKEND')
