"""P58 の秒を 2 つの版で比べる (1 問ずつ、腕を続けて、順番は問題ごとに入れ替え)。p58s.py スレッド 秒 種 旧 新 out"""
import json,os,subprocess,sys
W="/home/user/enomoto_solver"; sys.path.insert(0,W+"/scripts"); import run_miplib_benchmark as rb
from pathlib import Path
t,tl,sd,a,b,out=sys.argv[1:]
j=json.load(open(W+"/analysis/infeas_20261224/jobs_p58_t1_s1.json"))
done={(d["problem"],d["arm"]) for d in map(json.loads,open(out))} if os.path.exists(out) else set()
ps=os.environ["ONLY"].split() if os.environ.get("ONLY") else list(dict.fromkeys(x[0] for x in j))
for i,p in enumerate(ps):
    if (p,"old") in done and (p,"new") in done: continue
    for v,py in ([("old",a),("new",b)] if i%2==0 else [("new",b),("old",a)]):
        e={k:x for k,x in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=py,ENOMOTO_MIP_THREADS=t,ENOMOTO_T_MIP_SEED=sd,OPENBLAS_NUM_THREADS="1")
        r=subprocess.run([sys.executable,W+"/scripts/run_miplib_benchmark.py","--worker-ours",str(rb.fetch(p,Path(W)/".miplib_cache")),"--time-limit",tl,"--threads",t],env=e,cwd="/",capture_output=True,text=True,errors="replace")
        o=[l for l in r.stdout.splitlines() if l.startswith("{")]
        print(json.dumps({"problem":p,"arm":v,"rc":r.returncode,"result":json.loads(o[-1]) if o else None}),file=open(out,"a"),flush=True)
