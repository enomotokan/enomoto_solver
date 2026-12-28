"""cnt1s.py: P58 の LP で RANGE_ONESIDED が起きる回数を、食い違いの大きさ (目的値に対する相対) の桁ごとに数える (40 秒打ち切り、秒の比べではない)"""
import json,os,re,subprocess,sys,math
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
R="/home/user/enomoto_solver"; LIB=sys.argv[1]; ns=[]
for x in json.load(open(R+"/analysis/turia_20261225/jobs5.json"))[:68]:
    if x[0] not in ns: ns.append(x[0])
def one(n):
    e={k:w for k,w in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(PYTHONPATH=LIB,OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="1",ENOMOTO_DEBUG_RANGE_ONESIDED="1")
    r=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",f"{R}/.miplib_cache/{n}.mps","--time-limit","40","--threads","1"],env=e,capture_output=True,text=True,errors="replace",cwd="/")
    c=Counter(); k=0
    for g,o,w in re.findall(r"gap bound (\S+) \(objective (\S+)\).*-> (.*)",r.stderr):
        c[math.floor(math.log10(float(g)/max(1,abs(float(o)))))]+=1; k+=w=="kept"
    q=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")),{})
    return n,q.get("status"),q.get("objective"),q.get("nodes"),sum(c.values()),k,dict(sorted(c.items()))
with ThreadPoolExecutor(3) as ex:
    for r in ex.map(one,ns): print(*r,sep=" | ",flush=True)
print("end")
