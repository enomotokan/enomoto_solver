"""当方の前処理の途中 (プロービングの直前) の問題 <問題>.pre_0.mps と、前処理の終わりの境界・衝突の表 <問題>.edges を作業木 (94aefd0ddf) の既存の診断で書き出す。python3 dump.py 問題 [スレッド]"""
import sys,os
sys.path.insert(0,"/home/user/enomoto_solver/scripts")
import run_miplib_benchmark as rb, subprocess
from pathlib import Path
S="/tmp/claude-0/s/696821459100/scratchpad"; p=sys.argv[1]; th=sys.argv[2] if len(sys.argv)>2 else "1"
mps=str(rb.fetch(p,Path("/home/user/enomoto_solver/.miplib_cache")))
env={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1",PYTHONPATH=S+"/wt/python",ENOMOTO_MIP_LOG="1",ENOMOTO_T_MIP_SEED="1",ENOMOTO_MIP_THREADS=th,ENOMOTO_MIP_DIAG_PREDUMP=f"{S}/pd2/{p}.edges",ENOMOTO_T_MIP_DIAG_PREDUMP_MAX_EDGES="20000000")
env["ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED"]=f"{S}/pd2/{p}.pre"
r=subprocess.run([sys.executable,S+"/wt/scripts/run_miplib_benchmark.py","--worker-ours",mps,"--time-limit","600","--threads",th],env=env,cwd=S+"/wt",capture_output=True,text=True,timeout=1500)
open(f"{S}/pd2/{p}.log","w").write(r.stdout+r.stderr); 
e=f"{S}/pd2/{p}.edges"; print(p,r.returncode,[l.strip() for _,l in zip(range(400000),open(e)) if l[0] in "HX"] if os.path.exists(e) else r.stdout[-200:], os.path.exists(f"{S}/pd2/{p}.pre_0.mps"),flush=True)
