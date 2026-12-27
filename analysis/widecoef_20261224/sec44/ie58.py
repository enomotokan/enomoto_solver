"""P58 の 68 問で ENOMOTO_T_MIP_INT_ROWERR=3 / 7 の道筋 (状態・ノード・値) を比べる。1T 20 秒 (時間の比べではない)"""
import json,os,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
S="/tmp/claude-0/s/690987479085/scratchpad"; R="/home/user/enomoto_solver"; P=[]
for x in json.load(open(R+"/analysis/turia_20261225/jobs5.json"))[:68]:
    if x[0] not in P: P.append(x[0])
def one(a):
    n,v=a; e={k:w for k,w in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(PYTHONPATH=f"{S}/libj/python",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="1",ENOMOTO_T_MIP_INT_ROWERR=v,ENOMOTO_MIP_LOG="1",ENOMOTO_DEBUG_ROWERR="1")
    r=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",f"{R}/.miplib_cache/{n}.mps","--time-limit","20","--threads","1"],env=e,capture_output=True,text=True,errors="replace",cwd="/")
    q=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")),{})
    L=[l for l in r.stderr.splitlines() if "ROWERR" in l and "unowned" in l]
    root=[l.split("(")[0] for l in r.stderr.splitlines() if l.startswith("Root cuts")][:3]
    return q.get("status"),q.get("nodes"),q.get("objective"),root,(L[-1][:200] if L else "")
def pair(n): return n,one((n,"3")),one((n,"7"))
with ThreadPoolExecutor(3) as ex:
    for n,a,b in ex.map(pair,P):
        same = a[0]==b[0] and (a[1]==b[1] or a[0]!="optimal") and a[3]==b[3]
        print("同じ" if same else "違う",n,a[:3],b[:3],"" if a[4]==b[4] else f"\n   {a[4]}\n   {b[4]}",flush=True)
print("end")
