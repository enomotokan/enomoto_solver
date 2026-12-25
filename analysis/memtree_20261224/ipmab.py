# 整数の印を外した LP を内点法 + クロスオーバーで解いて比べる: ipmab.py 出力 回数 版,版 スレッド,.. 問題..
import json,os,subprocess,sys
out,R,vs,ts=sys.argv[1],int(sys.argv[2]),sys.argv[3].split(','),sys.argv[4].split(',')
C=r'''
import json,sys,time,resource
import enomoto_solver as e
from enomoto_solver import _core
M=e.Model(); M.readModel(sys.argv[1]); t0=time.time()
s=M.solve(lp_solver="ipm_crossover",threads=int(sys.argv[2]),time_limit=300.0)
print("RESULT "+json.dumps({"status":s.status,"obj":s.objective,"t":round(time.time()-t0,2),"rss":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024,"ev":_core.last_solve_events()}))
'''
for p in sys.argv[5:]:
  for t in ts:
    for r in range(R):
      for v in (vs if r%2==0 else vs[::-1]):
        env={a:b for a,b in os.environ.items() if not a.startswith('ENOMOTO_')}; env.update(PYTHONPATH=f'/home/user/es_ab/{v}/python',OPENBLAS_NUM_THREADS='1')
        o=subprocess.run([sys.executable,'-c',C,f'/home/user/miplib_dl/lp_{p}.mps',t],env=env,capture_output=True,text=True)
        l=[x for x in o.stdout.splitlines() if x.startswith('RESULT')]
        d=json.loads(l[0][7:]) if l else {"err":o.stderr[-300:]}
        d.update(p=p,T=t,v=v); open(out,'a').write(json.dumps(d)+'\n')
        print(p,t,v,d.get('status'),d.get('obj'),d.get('t'),d.get('rss'),[e for e in d.get('ev',[]) if 'ipm' in str(e).lower() or 'cross' in str(e).lower()][:4],d.get('err',''),flush=True)
