import json,os,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
S="/tmp/claude-0/s/219374901752/scratchpad"; R="/home/user/enomoto_solver"
P=json.load(open(R+"/analysis/lcggain_20261208/p58.json")); P=list(P) if not isinstance(P,dict) else list(P)
W='''
import sys
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
m=bh._read_our_model(Path(sys.argv[1]))[0]
r=m.solve(None,False,100.0,None,4000,1)
print("R",r["status"],r.get("nodes"),repr(r["objective"]),repr(r["best_bound"]))
'''
def one(x):
    p,t=x; e={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1",PYTHONHASHSEED="0",PYTHONPATH=S+"/t2",ENOMOTO_T_MIP_SEED="1")
    if t=="check": e["ENOMOTO_MIP_TREEFAST_CHECK"]="1"
    else: e["ENOMOTO_MIP_TREEFAST"]=t
    r=subprocess.run([sys.executable,"-c",W,f"{R}/.miplib_cache/{p}.mps"],env=e,capture_output=True,text=True,cwd="/")
    o=next((l for l in r.stdout.splitlines() if l.startswith("R ")),"CRASH "+r.stderr[-200:])
    c=[l for l in r.stderr.splitlines() if "TREEFAST_CHECK" in l]
    return p,t,o,c[:2]
J=[(p,t) for p in P for t in ("pcrbzw","pcrbzwa")]
D={}
with ThreadPoolExecutor(4) as ex:
    for p,t,o,c in ex.map(one,J):
        D.setdefault(p,{})[t]=(o,c)
        if t=="pcrbzwa":
            d=D[p]; tl=any("time_limit" in v[0] for v in d.values())
            print(p,"TL" if tl else "SAME" if d["pcrbzw"][0]==o else "DIFF",o[:90],c[-1] if c else "-",*( [] if d["pcrbzw"][0]==d["pcrbzwa"][0] else [d["pcrbzw"][0],d["pcrbzwa"][0]]),flush=True)
print("DONE")
