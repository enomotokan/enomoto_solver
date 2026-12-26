"""P58 のうち 37 節の直しの数えが 0 でなく時間切れの問題を、ノード数で止めて (1T)、札 2 つの 0 と 1 で LP 反復数・上界・下界が同じか"""
import sys,os,subprocess,re
from concurrent.futures import ThreadPoolExecutor
S="/tmp/claude-0/s/690987479085/scratchpad"; R="/home/user/enomoto_solver"
C='import sys; sys.path.insert(0,"/home/user/enomoto_solver/scripts"); import run_miplib_benchmark as b; from pathlib import Path; from enomoto_solver import benchmark_highs as bh; m=b._read_our_model_compat(bh,Path(sys.argv[1]))[0]; r=m.solve(None,False,900.0,None,int(sys.argv[2]),1); print("ANS",r["status"],r["objective"],r["best_bound"],r["nodes"])'
def run(a):
    n,k,v=a
    e={x:w for x,w in os.environ.items() if not x.startswith("ENOMOTO_")}
    e.update(PYTHONPATH=f"{S}/libc/python",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="1",ENOMOTO_MIP_LOG="1",ENOMOTO_T_ROWERR_CHAIN=v,ENOMOTO_T_LPCHECK_COST=v)
    r=subprocess.run([sys.executable,"-c",C,f"{R}/.miplib_cache/{n}.mps",str(k)],env=e,capture_output=True,text=True,errors="replace",cwd="/")
    return n,k,v,[l for l in r.stdout.splitlines() if l.startswith("ANS")] or r.stderr[-300:],(re.findall(r"lp_iters (\d+)",r.stderr) or [0])[-1]
with ThreadPoolExecutor(4) as ex:
    for r in ex.map(run,[(n,k,v) for n,k in (("mc11",3000),("csched008",3000),("neos-1456979",300),("net12",5),("dano3_5",5)) for v in "01"]): print(*r,flush=True)
