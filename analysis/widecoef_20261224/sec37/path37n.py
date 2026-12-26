"""37 節の直しで P58 の道筋が変わるか: 1T、60 秒、同じ版で札 2 つを 0 と 1 にして、秒を除いた印字の初めて違う行を出す (秒の比べではない)"""
import sys,json,os,subprocess,re
from concurrent.futures import ThreadPoolExecutor
S="/tmp/claude-0/s/690987479085/scratchpad"; R="/home/user/enomoto_solver"; ns=[]
for x in json.load(open(R+"/analysis/turia_20261225/jobs5.json"))[:68]:
    if x[0] not in ns: ns.append(x[0])
def run(n,v):
    e={k:w for k,w in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(PYTHONPATH=f"{S}/libc/python",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="1",ENOMOTO_MIP_LOG="1",ENOMOTO_T_ROWERR_CHAIN=v,ENOMOTO_T_LPCHECK_COST=v)
    r=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",f"{R}/.miplib_cache/{n}.mps","--time-limit","60","--threads","1"],env=e,capture_output=True,text=True,errors="replace",cwd="/")
    q=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")),{})
    return [q.get("status"),q.get("nodes"),(re.findall(r"lp_iters (\d+)",r.stderr) or [None])[-1],q.get("objective"),r.stderr.count("solving again without presolve")]
def one(n):
    a,b=run(n,"0"),run(n,"1"); return n,("同じ" if a==b else "違う"),a,b
with ThreadPoolExecutor(4) as ex:
    for r in ex.map(one,ns): print(*r,sep=" | ",flush=True)
print("end")
