import sys,json,os,re,subprocess
S='/tmp/claude-0/s/791432708103/scratchpad'; R='/home/user/enomoto_solver'
with open(S+'/coll3.jsonl','w') as fo:
  for n in ('rentacar','neos-5078479-escaut','milo-v12-6-r1-58-1'):
    for sd in '12':
      for rw in ('01' if sd=='1' else '10'):
        e={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}
        e.update(PYTHONPATH=S+'/pathpkg',OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_THREADS='1',ENOMOTO_MIP_LOG='1',ENOMOTO_T_MIP_SEED=sd,ENOMOTO_T_ROWERR=rw,ENOMOTO_DEBUG_ROWERR='1')
        r=subprocess.run([sys.executable,R+'/scripts/run_miplib_benchmark.py','--worker-ours',f'{S}/coll/{n}.mps.gz','--time-limit','300','--threads','1'],env=e,capture_output=True,text=True,cwd='/')
        t=r.stderr+r.stdout; d=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith('{')),{})
        L=lambda p:(re.findall(p,t) or [None])[-1]
        fo.write(json.dumps([n,'種'+sd,'ROWERR='+rw,d,L(r'nodes +(\d+) open'),L(r' lb (\S+)'),L(r'lp_iters (\d+)'),L(r'ROWERR end: (.*)')])+'\n'); fo.flush()
