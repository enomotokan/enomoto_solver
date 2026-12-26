import json, os, subprocess, sys, math, glob
S="/tmp/claude-0/s/879952414304/scratchpad"; NM=sys.argv[1]; f=f"/home/user/enomoto_solver/.miplib_cache/{NM}.mps"; f=f if os.path.exists(f) else f+".gz"; assert os.path.exists(f),f; out=S+f"/o35/rep_{NM}.jsonl"; R=[]
for s in range(0,10):
    for v in (("v34","v35f") if s%2 else ("v35f","v34")):
        e={a:b for a,b in os.environ.items() if not a.startswith("ENOMOTO_")}; e.update(PYTHONPATH=f"{S}/{v}/python",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="4")
        if s>=5: e["ENOMOTO_T_MIP_SEED"]=str(s-4)
        p=subprocess.run([sys.executable,"/home/user/es_mg/scripts/run_miplib_benchmark.py","--worker-ours",f,"--time-limit","60","--threads","4"],env=e,cwd="/",capture_output=True,text=True,errors="replace")
        o=[l for l in p.stdout.splitlines() if l.startswith("{")]; r=json.loads(o[-1]) if o else {"status":"crash"}; r=dict(v=v,k=s,status=r["status"],obj=r.get("objective"),time=r.get("time")); R.append(r); open(out,"a").write(json.dumps(r)+"\n")
print(NM)
for v in ("v34","v35f"): q=[r for r in R if r["v"]==v]; print(v,[(r["status"][:4],r["obj"],round(r["time"] or -1,1)) for r in q],"平均",sum(r["time"] or 60 for r in q)/len(q))
