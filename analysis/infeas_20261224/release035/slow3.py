"""既定の種 10 回と種 11〜20 を 1 回ずつ、4T・上限 120 秒、0.3.4・B・束を順ぐりに (新しい走だけで判定する)"""
import json, os, subprocess, sys
S="/tmp/claude-0/s/879952414304/scratchpad"; V=["v34","v35B","v35f"]; out=S+"/o35/slow3.jsonl"
done={(r["n"],r["v"],r["k"]) for r in map(json.loads,open(out))} if os.path.exists(out) else set()
for n in ("30n20b8","neos-911970"):
    for k in range(20):
        for v in V[k%3:]+V[:k%3]:
            if (n,v,k) in done: continue
            e={a:b for a,b in os.environ.items() if not a.startswith("ENOMOTO_")}; e.update(PYTHONPATH=f"{S}/{v}/python",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="4",ENOMOTO_MIP_LOG="1")
            if k>=10: e["ENOMOTO_T_MIP_SEED"]=str(k+1)
            p=subprocess.run([sys.executable,"/home/user/es_mg/scripts/run_miplib_benchmark.py","--worker-ours",f"/home/user/enomoto_solver/.miplib_cache/{n}.mps","--time-limit","120","--threads","4"],env=e,cwd="/",capture_output=True,text=True,errors="replace")
            o=[l for l in p.stdout.splitlines() if l.startswith("{")]; r=json.loads(o[-1]) if o else {"status":"crash"}
            open(out,"a").write(json.dumps(dict(n=n,v=v,k=k,status=r["status"],obj=r.get("objective"),time=r.get("time"),nodes=r.get("nodes"),guard=p.stderr.count("helper fixes discarded")))+"\n")
