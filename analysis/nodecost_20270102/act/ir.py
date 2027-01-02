# 命令数: python3 ir.py <python/> <問題> <節> <TREEFAST|-> <種>
import sys,subprocess,os,re,tempfile
pp,p,nl,tf,sd=sys.argv[1:6]
W='''
import sys
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
m=bh._read_our_model(Path(sys.argv[1]))[0]
r=m.solve(None,False,1e5,None,int(sys.argv[2]),1)
print("R",r["status"],r.get("nodes"),r["objective"],r["best_bound"])
'''
env={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1",PYTHONHASHSEED="0",PYTHONPATH=pp,ENOMOTO_T_MIP_SEED=sd)
if tf!="-": env["ENOMOTO_MIP_TREEFAST"]=tf
o=f"{os.environ.get('CG','/tmp/claude-0/s/219374901752/scratchpad/cg')}/{p}.{nl}.{tf}.{sd}.out"; os.makedirs(os.path.dirname(o),exist_ok=True)
r=subprocess.run(["valgrind","--tool=callgrind","--compress-strings=yes",f"--callgrind-out-file={o}",sys.executable,"-c",W,f"/home/user/enomoto_solver/.miplib_cache/{p}.mps",nl],env=env,capture_output=True,text=True,cwd="/")
ir=re.search(r"Collected : (\d+)",r.stderr); print(p,nl,tf,sd,ir and ir[1],[l for l in r.stdout.splitlines() if l.startswith("R ")] or r.stderr[-500:],flush=True)
