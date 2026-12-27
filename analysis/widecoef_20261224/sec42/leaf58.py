"""P58 の 68 問で、LCG の葉の直し (LEAF_OPEN) に触れた回数。1T・4T 15 秒"""
import json,os,subprocess,re,sys
from concurrent.futures import ThreadPoolExecutor
S="/tmp/claude-0/s/690987479085/scratchpad"; R="/home/user/enomoto_solver"; P=[]
for x in json.load(open(R+"/analysis/turia_20261225/jobs5.json"))[:68]:
    if x[0] not in P: P.append(x[0])
def one(a):
    n,t=a; e={k:w for k,w in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(PYTHONPATH=f"{S}/libh2/python",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS=t,ENOMOTO_DEBUG_FEASABS="1")
    r=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",f"{R}/.miplib_cache/{n}.mps","--time-limit","15","--threads",t],env=e,capture_output=True,text=True,errors="replace",cwd="/")
    q=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")),{})
    return n,t,q.get("status"),q.get("nodes"),"葉",len(re.findall("LCG leaf without",r.stderr)),"良い点",len(re.findall("better point true",r.stderr)),"締まらない解",len(re.findall("did not tighten",r.stderr))
print(len(P),flush=True)
with ThreadPoolExecutor(1) as ex:
    for t in "14":
        for r in ex.map(one,[(n,t) for n in P]): print(*r,sep=" ",flush=True)
print("end")
