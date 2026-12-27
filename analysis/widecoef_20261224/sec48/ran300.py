"""ran14x18-disj-8 4T 300 秒: NODEINF=1 / 3 を種 1〜3 で直列・交互: ran300.py 版 結果.jsonl"""
import gzip,json,os,re,subprocess,sys,time
R="/home/user/enomoto_solver"; LIB,OUT=sys.argv[1:3]; L=OUT[:-6]+"_logs"; os.makedirs(L,exist_ok=True)
done={(r["arm"],r["seed"]) for r in map(json.loads,open(OUT))} if os.path.exists(OUT) else set()
for s in (1,2,3):
    for a in ((1,3) if s%2 else (3,1)):
        if (a,s) in done: continue
        e={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO_")}
        e.update(PYTHONPATH=LIB,OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="4",ENOMOTO_MIP_LOG="1",ENOMOTO_T_MIP_SEED=str(s),ENOMOTO_T_MIP_NODEINF=str(a))
        r=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",R+"/.miplib_cache/ran14x18-disj-8.mps","--time-limit","300","--threads","4"],env=e,capture_output=True,text=True,errors="replace",cwd="/")
        d=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")),{}); gzip.open(f"{L}/n{a}_s{s}.log.gz","wt").write(r.stderr)
        b=re.findall(r"best bound (\S+?),",r.stderr); m=re.findall(r"marginal LP infeasibility.*",r.stderr)
        print(json.dumps(dict(arm=a,seed=s,time=d.get("time"),status=d.get("status"),nodes=d.get("nodes"),obj=d.get("objective"),bound=b[-1] if b else None,marg=(m or [""])[-1][:260])),file=open(OUT,"a"),flush=True)
print("end")
