import sys,os,subprocess,time,threading
sys.path.insert(0,'/home/user/enomoto_solver/scripts')
import run_miplib_benchmark as rb
from pathlib import Path
WT=Path('/home/user/enomoto_solver')
p,tl,th,out=sys.argv[1],sys.argv[2],sys.argv[3],sys.argv[4]
extra=dict(a.split('=',1) for a in sys.argv[5:])
mps=rb.fetch(p,WT/'.miplib_cache')
env={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}
env.update({"ENOMOTO_MIP_THREADS":th,"ENOMOTO_T_MIP_SEED":"1","ENOMOTO_MIP_LOG":"1",**extra})
t0=time.time()
pr=subprocess.Popen([str(WT/'.venv/bin/python'),str(WT/'scripts/run_miplib_benchmark.py'),'--worker-ours',str(mps),'--time-limit',tl,'--threads',th],cwd=WT,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
f=open(out,'w')
def pump():
    for l in pr.stderr: f.write(f"{time.time()-t0:.2f}\t{l}"); f.flush()
tp=threading.Thread(target=pump);tp.start()
o,_=pr.communicate();tp.join()
f.write(f"WALL {time.time()-t0:.2f}\nOUT {o.strip().splitlines()[-1] if o.strip() else ''}\n");f.close()
