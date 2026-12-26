"""P58 の既定の道筋を 2 つの版で比べる (1T、秒の上限つき)。python3 pathcmp.py 並べる数 秒 旧の python 新の python"""
import json,os,re,subprocess,sys
from concurrent.futures import ThreadPoolExecutor as T
W="/home/user/enomoto_solver"; sys.path.insert(0,W+"/scripts")
import run_miplib_benchmark as rb
from pathlib import Path
j=json.load(open(W+"/analysis/infeas_20261224/jobs_p58_t1_s1.json"))
ps=list(dict.fromkeys(x[0] for x in j))
np,tl,a,b=int(sys.argv[1]),sys.argv[2],sys.argv[3],sys.argv[4]
if os.environ.get("ONLY"): ps=os.environ["ONLY"].split()
keep=re.compile(r"MIP: (cut round|new incumbent|presolve: rows|root LP|solve returned|global fixed|the root|presolve again|HNFPRE)|HNFPRE:")
def run(p,py):
    m=rb.fetch(p,Path(W)/".miplib_cache")
    e={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO_")}; x=os.environ.get("XB") if py==b else None; e.update(dict([x.split("=")]) if x else {}); e.update(PYTHONPATH=py,ENOMOTO_MIP_LOG="1",ENOMOTO_MIP_THREADS="1",ENOMOTO_T_MIP_SEED="1",OPENBLAS_NUM_THREADS="1")
    r=subprocess.run([sys.executable,W+"/scripts/run_miplib_benchmark.py","--worker-ours",str(m),"--time-limit",tl,"--threads","1"],env=e,cwd="/",capture_output=True,text=True,errors="replace")
    o=[l for l in r.stdout.splitlines() if l.startswith("{")]; d=json.loads(o[-1]) if o else {}
    return (d.get("status"),d.get("nodes"),d.get("objective")),[re.sub(r"\d+\.\d+ ?s\b|\(\d+\.\d+ ?s?\)|\d+\.\d+ sec\w*","#",l) for l in r.stderr.splitlines() if keep.match(l) and 'CUTFLAT rate' not in l]
def one(p):
    (ra,la),(rb_,lb)=run(p,a),run(p,b)
    i=next((i for i,(u,v) in enumerate(zip(la,lb)) if u!=v),None)
    both=ra[0]==rb_[0]=="optimal"
    s="同じ" if (ra==rb_ or not both) and i is None else "違い"
    return f"{s} {p} {ra} {rb_} 行 {len(la)}/{len(lb)}"+("" if i is None else f"\n   旧 {la[i][:170]}\n   新 {lb[i][:170]}")
with T(np) as ex:
    for r in ex.map(one,ps): print(r,flush=True)
