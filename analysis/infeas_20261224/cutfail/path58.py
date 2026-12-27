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
    e={k:x for k,x in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=f"{S}/v38/python",ENOMOTO_MIP_LOG="1",ENOMOTO_MIP_THREADS="1",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_CUTFAIL_CHECK=v)
    r=subprocess.run([sys.executable,S+"/hb4/scripts/run_miplib_benchmark.py","--worker-ours",str(m),"--time-limit",sys.argv[1],"--threads","1"],env=e,cwd="/",capture_output=True,text=True,errors="replace")
    o=[l for l in r.stdout.splitlines() if l.startswith("{")]; d=json.loads(o[-1]) if o else {"status":"crash","rc":r.returncode}
    d["vubagg"]=sum(map(int,re.findall(r"VUBAGG (\d+) columns",r.stderr))); d["cf"]=r.stderr.count("CUTFAIL_CHECK:"); return p,v,d
out=open(S+"/o39/path58.jsonl","w"); R={}
with ThreadPoolExecutor(3) as ex:
    for p,v,d in ex.map(f,[(p,v) for p in ps for v in("0","1")]):
        out.write(json.dumps({"p":p,"v":v,"r":d})+"\n"); out.flush(); R[p,v]=d
same=diff=tl=0
for p in ps:
    a,b=R[p,"0"],R[p,"1"]; k=lambda d:(d.get("status"),d.get("nodes"),d.get("objective"),d.get("bound"))
    if a.get("status")==b.get("status")=="time_limit": tl+=1
    elif k(a)==k(b): same+=1
    else: diff+=1; print("違い",p,k(a),round(a.get("time",0),1),k(b),round(b.get("time",0),1))
    if b.get("cf"): print("CUTFAIL",p,b["cf"])
print("問",len(ps),"解けて同じ",same,"両方時間切れ",tl,"違い",diff)
