"""小さい誤差の行を木へ渡す前に緩めた数 (ROWERR_LP) を、手元の問題で: 閾値 1e-9 / 1e-6 / 札 0。1T・15 秒"""
import json,os,subprocess,re,sys,glob
from concurrent.futures import ThreadPoolExecutor
S="/tmp/claude-0/s/690987479085/scratchpad"; R="/home/user/enomoto_solver"
P58=[]
for x in json.load(open(R+"/analysis/turia_20261225/jobs5.json"))[:68]:
    if x[0] not in P58: P58.append(x[0])
F=sorted(glob.glob(R+"/.miplib_cache/*.mps"),key=os.path.getsize)
F=[f for f in F if os.path.getsize(f)<20e6]
names=P58+[os.path.basename(f)[:-4] for f in F if os.path.basename(f)[:-4] not in P58]
def run(n,**kw):
    e={k:w for k,w in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(PYTHONPATH=f"{S}/libk/python",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="1",ENOMOTO_MIP_LOG="1",ENOMOTO_DEBUG_ROWERR="1",**kw)
    r=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",f"{R}/.miplib_cache/{n}.mps","--time-limit","15","--threads","1"],env=e,capture_output=True,text=True,errors="replace",cwd="/")
    q=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")),{})
    v=[float(x) for x in re.findall(r"^ROWERR_LP.* by (\S+)",r.stderr,re.M)]
    return [q.get("status"),q.get("nodes"),q.get("objective"),len(v),max(v,default=0)]
def one(n):
    a=run(n)
    if a[3]==0: return n,("P58" if n in P58 else "-"),"0",a[:3]
    return n,("P58" if n in P58 else "-"),"載る",a,"1e-6:",run(n,ENOMOTO_T_AMPL_TOL="1e-6"),"札0:",run(n,ENOMOTO_T_ROWERR_AMPL="0")
print(len(P58),len(names),flush=True)
with ThreadPoolExecutor(2) as ex:
    for r in ex.map(one,names): print(*r,sep=" | ",flush=True)
print("end")
