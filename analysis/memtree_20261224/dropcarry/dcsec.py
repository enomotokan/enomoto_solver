"""再スタートで列を落とす試作の比べ (直列、交互)。python3 dcsec.py 出力 スレッド 上限 種,.. 名=KEY=VAL+..;名=.. 問題.."""
import sys,os,re,json,subprocess
out,th,tl,seeds,arms=sys.argv[1:6]; A=[(a.split(':',1)+[''])[:2] for a in arms.split(';')]
done={(r['p'],r['seed'],r['arm']) for r in map(json.loads,open(out))} if os.path.exists(out) else set()
W="import resource,subprocess,sys;r=subprocess.run(sys.argv[1:],capture_output=True,text=True);print(r.stdout);sys.stderr.write(r.stderr);print('RSS',resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss//1024)"
for k,s in enumerate(seeds.split(',')):
  for i,p in enumerate(sys.argv[6:]):
    f=next(x for x in (f'/home/user/enomoto_solver/.miplib_cache/{p}.mps',f'/home/user/miplib_dl/{p}.mps') if os.path.exists(x))
    if s[0]=='v':  # v1・v2 = 行と列を並べ替えた問題 (種は 1)
        g=f'/home/user/miplib_perm/{p}__v{s[1:]}.mps'
        if not os.path.exists(g):
            os.makedirs(os.path.dirname(g),exist_ok=True); subprocess.run([sys.executable,'-I','/home/user/enomoto_solver/analysis/frac_20261226/permute_mps.py',f,g,s[1:]],check=True)
        f=g
    for a,kv in A[::1 if (i+k)%2==0 else -1]:
        if (p,s,a) in done: continue
        env={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}
        env.update(OPENBLAS_NUM_THREADS='1',PYTHONHASHSEED='0',PYTHONPATH='/home/user/es_ab/'+os.environ.get('VER','st4')+'/python',ENOMOTO_T_MIP_SEED='1' if s[0]=='v' else s,ENOMOTO_MIP_LOG='1')
        for q in filter(None,kv.split('+')): x,y=q.split('=',1); env[x]=y
        r=subprocess.run([sys.executable,'-c',W,sys.executable,'/home/user/enomoto_solver/scripts/run_miplib_benchmark.py','--worker-ours',f,'--time-limit',tl,'--threads',th],env=env,capture_output=True,text=True,cwd='/'); t=r.stderr; o=r.stdout
        j=next((json.loads(l) for l in reversed(o.splitlines()) if l.startswith('{')),{})
        d=dict(p=p,th=th,seed=s,arm=a,status=j.get('status'),obj=j.get('objective'),bound=j.get('bound'),nodes=j.get('nodes'),time=j.get('time'),rss=int(re.findall(r'RSS (\d+)',o)[-1]),rst=re.findall(r'pseudocost observations.*?nodes (\d+)',t),drop=re.findall(r'RESTART_DROP_FIXED: columns (\d+) -> (\d+)',t),proof=re.findall(r'MIP: [^\n]*(?:proof|dual ray)[^\n]*',t)[-3:])
        open(out,'a').write(json.dumps(d,ensure_ascii=False)+'\n'); print(p,s,a,d['status'],d['nodes'],d['time'],d['rss'],d['rst'],flush=True)
print('DCSECDONE')
