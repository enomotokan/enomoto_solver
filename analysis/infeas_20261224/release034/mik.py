import json,os,subprocess,sys,random
W="/home/user/enomoto_solver"; sys.path.insert(0,W+"/scripts"); import run_miplib_benchmark as rb
from pathlib import Path
S='/tmp/claude-0/s/879952414304/scratchpad/'; g=random.Random(3)
for i in range(12):
    A=["vE","v34","v34f"]; g.shuffle(A)
    for v in A:
        e={k:x for k,x in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=S+v+"/python",ENOMOTO_MIP_THREADS="1",ENOMOTO_T_MIP_SEED="1",OPENBLAS_NUM_THREADS="1")
        r=subprocess.run([sys.executable,W+"/scripts/run_miplib_benchmark.py","--worker-ours",str(rb.fetch(sys.argv[1],Path(W)/".miplib_cache")),"--time-limit","60","--threads","1"],env=e,cwd="/",capture_output=True,text=True)
        d=json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1]); print(json.dumps({"i":i,"arm":v,"time":d["time"],"nodes":d["nodes"]}),flush=True)
