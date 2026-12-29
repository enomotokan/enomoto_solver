"""INT_SNAP の前 (libH) と後 (libJ) で P58 の 1T の道筋が変わるか (60 秒、4 本並列)。"""
import json,os,re,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
R="/home/user/enomoto_solver"; S="/tmp/claude-0/s/690987479085/scratchpad/"; ns=[]
C=os.environ.get("CACHE",R+"/.miplib_cache")
for x in json.load(open(R+"/analysis/turia_20261225/jobs5.json"))[:68]:
    if x[0] not in ns: ns.append(x[0])
def run(n,lib):
    e={k:w for k,w in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(PYTHONPATH=S+lib+"/python",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="1",ENOMOTO_MIP_LOG="1")
    r=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",f"{C}/{n}.mps","--time-limit","60","--threads","1"],env=e,capture_output=True,text=True,errors="replace",cwd="/")
    q=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")),{})
    return [re.sub(r"\d+(\.\d+)?(e-?\d+)? ?(ms|s|%|MB|GB)\b|\d+(\.\d+)?%|t \d+\.\d+","T",l) for l in r.stderr.splitlines()],(q.get("status"),q.get("nodes"),q.get("objective"))
def one(n):
    (a,x),(b,y)=run(n,"libH"),run(n,"libJ"); k=next((i for i in range(min(len(a),len(b))) if a[i]!=b[i]),min(len(a),len(b)))
    return n,"同じ" if x==y else "違う",x,y,k,len(a),len(b),(a[k][:140] if k<len(a) else ""),(b[k][:140] if k<len(b) else "")
with ThreadPoolExecutor(4) as ex:
    for r in ex.map(one,ns): print(*r,sep=" | ",flush=True)
print("end")
