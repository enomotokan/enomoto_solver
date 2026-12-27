"""p58cross.py: P58 の問題で、許容の内のすれ違い (CROSS) と入れ替えが何回起きるか (1T 20 秒、段 2)"""
import json,os,re,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
R="/home/user/enomoto_solver"; LIB=sys.argv[1]; C=R+"/.miplib_cache"; ns=[]
for x in json.load(open(R+"/analysis/turia_20261225/jobs5.json"))[:68]:
    if x[0] not in ns: ns.append(x[0])
def run(n):
    e={k:w for k,w in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(PYTHONPATH=LIB,OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="1",ENOMOTO_DEBUG_CROSS="1",ENOMOTO_T_CROSS_SWAP="2")
    r=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",f"{C}/{n}.mps","--time-limit","20","--threads","1"],env=e,capture_output=True,text=True,errors="replace",cwd="/")
    L=[l for l in r.stderr.splitlines() if l.startswith("CROSS:")]; w=[float(re.search(r"width (\S+)",l)[1]) for l in L if "swap true" in l and "int false" in l]
    q=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")),{})
    return n,q.get("status"),"すれ違い",len(L),"連続の入れ替え",len(w),"うち 1e-9 超",sum(v>1e-9 for v in w),"最大幅",max(w,default=0)
with ThreadPoolExecutor(4) as ex:
    for r in ex.map(run,ns): print(*r,flush=True)
print("end")
