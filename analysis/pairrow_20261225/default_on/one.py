"""1 問を札の 0・d で解く: one.py <問題> <種> <腕> <スレッド> <秒>"""
import json,os,subprocess,sys
p,s,a,t,tl=sys.argv[1:6]; S='/tmp/claude-0/s/096189777443/scratchpad'; R='/home/user/enomoto_solver'
env={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}; env.update(OPENBLAS_NUM_THREADS='1',PYTHONPATH=S+'/pkdef',ENOMOTO_T_MIP_SEED=s)
if os.environ.get('LOG'): env['ENOMOTO_MIP_LOG']='1'
if a=='0': env['ENOMOTO_MIP_PAIRROW']='0'
r=subprocess.run([sys.executable,R+'/scripts/run_miplib_benchmark.py','--worker-ours',f'{R}/.miplib_cache/{p}.mps','--time-limit',tl,'--threads',t],env=env,capture_output=True,text=True,cwd='/',errors='replace')
if os.environ.get('LOG'): open(f'{S}/ver/{p}_{a}.log','w').write(r.stderr)
d=next(json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith('{')); print(json.dumps(dict(problem=p,seed=s,arm=a,threads=t,r=d)))
