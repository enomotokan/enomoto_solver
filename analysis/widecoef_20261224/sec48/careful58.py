"""P58 で慎重な解き直し (前処理なし) に入る回があるか: careful58.py 版/python スレッド 並列 (60 秒)"""
import json,os,re,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
R="/home/user/enomoto_solver"; LIB,T,P=sys.argv[1],sys.argv[2],int(sys.argv[3]); ns=[]
for x in json.load(open(R+"/analysis/turia_20261225/jobs5.json"))[:68]:
    if x[0] not in ns: ns.append(x[0])
K=re.compile(r"RISE_RESOLVE|without presolve|INFCHK|CAREFUL_1T|TPRE_RECHK|did not prove|solving again")
def run(n):
    e={k:w for k,w in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(PYTHONPATH=LIB,OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS=T,ENOMOTO_MIP_LOG="1")
    r=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",f"{R}/.miplib_cache/{n}.mps","--time-limit","60","--threads",T],env=e,capture_output=True,text=True,errors="replace",cwd="/")
    q=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")),{})
    return n,q.get("status"),q.get("nodes"),q.get("objective"),len(r.stderr.splitlines()),[l[:200] for l in r.stderr.splitlines() if K.search(l)]
with ThreadPoolExecutor(P) as ex:
    for r in ex.map(run,ns): print(*r,sep=" | ",flush=True)
print("end")
