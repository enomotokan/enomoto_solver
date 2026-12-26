"""P58 4T で HEURBAL の札が実際に何かを切った・飛ばした問題を拾う: scan4.py 秒 種 札"""
import json,os,subprocess,sys
from pathlib import Path
W="/home/user/enomoto_solver"; S="/tmp/claude-0/s/879952414304/scratchpad"; sys.path.insert(0,W+"/scripts")
import run_miplib_benchmark as rb
ps=list(dict.fromkeys(x[0] for x in json.load(open(W+"/analysis/infeas_20261224/jobs_p58_t1_s1.json"))))
for p in ps:
    m=rb.fetch(p,Path(W)/".miplib_cache")
    e={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=S+"/hb4/python",ENOMOTO_MIP_LOG="1",ENOMOTO_MIP_THREADS="4",ENOMOTO_T_MIP_SEED=sys.argv[2],OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_HEURBAL=sys.argv[3])
    r=subprocess.run([sys.executable,W+"/scripts/run_miplib_benchmark.py","--worker-ours",str(m),"--time-limit",sys.argv[1],"--threads","4"],env=e,cwd="/",capture_output=True,text=True,errors="replace")
    h=[l for l in r.stderr.splitlines() if "HEURBAL" in l]; o=[l for l in r.stdout.splitlines() if l.startswith("{")]; d=json.loads(o[-1]) if o else {}
    print("変" if h else "同",p,d.get("status"),round(d.get("time",0),1),len(h),[x[5:90] for x in h[:3]],flush=True)
