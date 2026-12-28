"""確定版だけで、前に解けた 44 問 (1T) の道筋を見る。その後 noswot と同じ道筋の 4 問を 0.3.7・確定版で交互に 3 回"""
import json,os,subprocess,sys
from pathlib import Path
W="/home/user/enomoto_solver"; S="/tmp/claude-0/s/879952414304/scratchpad"; sys.path.insert(0,W+"/scripts")
import run_miplib_benchmark as rb
def f(p,v,tl="60"):
    m=rb.fetch(p,Path(W)/".miplib_cache"); e={k:x for k,x in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=f"{S}/{v}/python",ENOMOTO_MIP_THREADS="1",OPENBLAS_NUM_THREADS="1")
    r=subprocess.run([sys.executable,S+"/hb4/scripts/run_miplib_benchmark.py","--worker-ours",str(m),"--time-limit",tl,"--threads","1"],env=e,cwd="/",capture_output=True,text=True,errors="replace")
    o=[l for l in r.stdout.splitlines() if l.startswith("{")]; return json.loads(o[-1]) if o else {"status":"crash"}
k=lambda d:(d.get("status"),d.get("nodes"),d.get("objective"),d.get("bound"))
O={}
for l in open(S+"/o38d/path58.jsonl"):
    d=json.loads(l)
    if d["v"]=="v37b": O[d["p"]]=d["r"]
fo=open(S+"/o38e/path44.jsonl","w"); n=0; D=[]
for p,a in O.items():
    if a["status"]!="optimal": continue
    b=f(p,"v38e"); fo.write(json.dumps({"p":p,"v":"v38e","r":b})+"\n"); fo.flush(); n+=1
    if k(a)!=k(b): D.append(p); print("違い",p,k(a),round(a["time"],1),k(b),round(b.get("time",0),1),flush=True)
print("比べた",n,"違い",len(D),flush=True)
for i in range(3):
    for p in dict.fromkeys(D+["noswot","mzzv42z","neos-911970","h80x6320d","mc11"]):
        for v in (("v37b","v38e") if i%2==0 else ("v38e","v37b")):
            b=f(p,v,"120"); fo.write(json.dumps({"p":p,"v":v,"i":i,"r":b})+"\n"); fo.flush(); print("REP",i,p,v,b.get("status"),b.get("nodes"),round(b.get("time",0),2),flush=True)
