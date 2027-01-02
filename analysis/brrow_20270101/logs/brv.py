import sys,json,re,subprocess,os
sys.path.insert(0,'/home/user/enomoto_solver/analysis/brrow_20270101')
import measure
from concurrent.futures import ThreadPoolExecutor
D="/tmp/claude-0/s/698379154544/scratchpad/brv";os.makedirs(D,exist_ok=True)
run=subprocess.run
def cap(*a,**k):
    r=run(*a,**k)
    if "env" in k: open(f"{D}/{os.path.basename(a[0][3])[:-4]}_{k['env']['ENOMOTO_MIP_BRROW']}","w").write("\n".join(l for l in r.stderr.splitlines() if l.startswith("BRV") or "switched on" in l or l.startswith("BRROW")))
    return r
measure.subprocess=type("S",(),{"run":staticmethod(cap)})
R={(r["p"],r["arm"]):r for r in map(json.loads,open(measure.D/"res_k.jsonl"))}
ps=sorted({p for p,a in R if a=="1ervk" and "switched_at 0" not in (R[p,a]["brrow"] or "switched_at 0")})
print(len(ps),flush=True)
S=subprocess;measure.subprocess.__dict__
def go(j):
    r=measure.one(*([j[0],"1",j[1],j[2],1,False])); print(j,r["status"],r["bound"],r["nodes"],r["time"],flush=True)
with ThreadPoolExecutor(4) as ex: list(ex.map(go,[(p,a,t) for p in ps for a,t in(("1ervKL",120.0),("1ervkL",300.0 if R[p,"1ervk"]["status"]=="optimal" else 120.0))]))
