"""確定版だけで、前に解けた 44 問 (1T) の道筋を見る。その後 noswot と同じ道筋の 4 問を 0.3.7・確定版で交互に 3 回"""
import json,os,subprocess,sys
from pathlib import Path
W="/home/user/enomoto_solver"; S="/tmp/claude-0/s/879952414304/scratchpad"; sys.path.insert(0,W+"/scripts")
import run_miplib_benchmark as rb
def f(p,v,tl="60"):
    m=rb.fetch(p,Path(W)/".miplib_cache"); e={k:x for k,x in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=f"{S}/{v}/python",ENOMOTO_MIP_THREADS="4",OPENBLAS_NUM_THREADS="1")
    r=subprocess.run([sys.executable,S+"/hb4/scripts/run_miplib_benchmark.py","--worker-ours",str(m),"--time-limit",tl,"--threads","4"],env=e,cwd="/",capture_output=True,text=True,errors="replace")
    o=[l for l in r.stdout.splitlines() if l.startswith("{")]; return json.loads(o[-1]) if o else {"status":"crash"}

import math,random
ps=list(dict.fromkeys(json.loads(l)["p"] for l in open(S+"/o38d/path58.jsonl")))
fo=open(S+"/o38e/p58t4.jsonl","w"); L=[]; T=[]
for i,p in enumerate(ps):
    R={}
    for v in (("v37b","v38e") if i%2==0 else ("v38e","v37b")):
        R[v]=f(p,v); fo.write(json.dumps({"p":p,"v":v,"r":R[v]})+"\n"); fo.flush()
    a,b=R["v37b"],R["v38e"]; g=lambda d:min(d.get("time",60),60) if d["status"]=="optimal" else 60
    L.append(math.log((g(b)+10)/(g(a)+10))); T.append((a["status"],b["status"]))
    print(p,a["status"],b["status"],round(a.get("time",0),1),round(b.get("time",0),1),a.get("nodes"),b.get("nodes"),a.get("objective"),b.get("objective"),flush=True)
m=sum(L)/len(L); s=(sum((x-m)**2 for x in L)/(len(L)-1)/len(L))**.5
print("問",len(L),"解けた",sum(a=="optimal" for a,b in T),sum(b=="optimal" for a,b in T),"(秒+10) の比",round(math.exp(m),4),round(math.exp(m-1.96*s),4),round(math.exp(m+1.96*s),4))
