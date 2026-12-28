"""P58 (68 問) 1T の道筋の比べ: 0.3.5 と 0.3.6。解けた問題は状態・ノード数・目的値・下界、時間切れは状態だけ。path58.py 上限秒"""
import json,os,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
W="/home/user/enomoto_solver"; S="/tmp/claude-0/s/879952414304/scratchpad"; sys.path.insert(0,W+"/scripts")
import run_miplib_benchmark as rb
ps=list(dict.fromkeys(x[0] for x in json.load(open(W+"/analysis/infeas_20261224/jobs_p58_t1_s1.json"))))
import re
def f(a):
    p,v=a; m=rb.fetch(p,Path(W)/".miplib_cache")
    e={k:x for k,x in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=f"{S}/{v}/python",ENOMOTO_MIP_LOG="1",ENOMOTO_MIP_THREADS="1",OPENBLAS_NUM_THREADS="1")
    r=subprocess.run([sys.executable,S+"/hb4/scripts/run_miplib_benchmark.py","--worker-ours",str(m),"--time-limit",sys.argv[1],"--threads","1"],env=e,cwd="/",capture_output=True,text=True,errors="replace")
    o=[l for l in r.stdout.splitlines() if l.startswith("{")]; d=json.loads(o[-1]) if o else {"status":"crash","rc":r.returncode}
    d["vubagg"]=sum(map(int,re.findall(r"VUBAGG (\d+) columns",r.stderr))); return p,v,d
out=open(S+"/o38d/path58.jsonl","w"); R={}
with ThreadPoolExecutor(1) as ex:
    for p,v,d in ex.map(f,[(p,v) for p in ps for v in("v37b","v38d")]):
        out.write(json.dumps({"p":p,"v":v,"r":d})+"\n"); out.flush(); R[p,v]=d
same=diff=tl=0
for p in ps:
    a,b=R[p,"v37b"],R[p,"v38d"]; k=lambda d:(d.get("status"),d.get("nodes"),d.get("objective"),d.get("bound"))
    if a.get("status")==b.get("status")=="time_limit": tl+=1
    elif k(a)==k(b): same+=1
    else: diff+=1; print("違い",p,k(a),round(a.get("time",0),1),k(b),round(b.get("time",0),1))
    if b.get("vubagg"): print("VUBAGG",p,b["vubagg"])
print("問",len(ps),"解けて同じ",same,"両方時間切れ",tl,"違い",diff)
import math
def tm(d): return d.get("time") if d.get("status")=="optimal" else float(sys.argv[1])
L=[(p,tm(R[p,"v37b"]),tm(R[p,"v38d"])) for p in ps]; L=[x for x in L if x[1] is not None and x[2] is not None]
r=[math.log((b+10)/(a+10)) for _,a,b in L]; m=sum(r)/len(r); sd=(sum((x-m)**2 for x in r)/(len(r)-1)/len(r))**.5
print("(秒+10) の比 候補/0.3.7: %.4f (95%% %.4f〜%.4f) %d 問"%(math.exp(m),math.exp(m-1.96*sd),math.exp(m+1.96*sd),len(r)))
