"""P58 で LAGDD=3 と既定を直列・交互に比べる: lagab.py 版の python 結果.jsonl スレッド 秒 種 [並べ替えの mps の置き場 q1|q2]  (済んだ走は飛ばす)"""
import gzip,json,os,re,subprocess,sys,time
R="/home/user/enomoto_solver"; H=R+"/analysis/acfix_20261226"; LIB,OUT,TH,SEC,SEED=sys.argv[1:6]; q=sys.argv[6] if len(sys.argv)>6 else ""
only=os.environ.get("ONLY","").split()
P=sorted({j[0] for f in ("jobs_pc_0.json","jobs_pc_1.json","jobs_pc_2.json") for j in json.load(open(f"{H}/{f}")) if j[4].startswith("p0def")})
if only: P=[p for p in P if p in only]
done={(r["p"],r["arm"],r["seed"],r["q"]) for r in map(json.loads,open(OUT))} if os.path.exists(OUT) else set()
print("問題",len(P),flush=True); L=OUT[:-6]+"_logs"; os.makedirs(L,exist_ok=True)
for k,p in enumerate(P):
    for arm in ((0,3) if (k+int(SEED))%2 else (3,0)):
        if (p,arm,SEED,q) in done: continue
        m=f"{R}/.miplib_cache/{p}.mps" if not q else f"{os.environ['QDIR']}/{p}_{q}.mps"
        e={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO_")}
        e.update(PYTHONPATH=LIB,OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS=TH,ENOMOTO_MIP_LOG="1",ENOMOTO_T_MIP_SEED=SEED,ENOMOTO_T_MIP_LAGDD=str(arm))
        t=time.time(); r=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",m,"--time-limit",SEC,"--threads",TH],env=e,capture_output=True,text=True,errors="replace",cwd="/")
        d=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")),{})
        c=re.findall(r"LAGDD: node bounds below the rounding checked in double-double (\d+), accepted (\d+)",r.stderr); rf=len(re.findall(r"ROOTFAIL",r.stderr))
        gzip.open(f"{L}/{p}_{arm}_s{SEED}{q}_t{TH}.log.gz","wt").write(r.stderr)
        print(json.dumps(dict(p=p,arm=arm,seed=SEED,q=q,th=TH,wall=round(time.time()-t,2),time=d.get("time"),status=d.get("status"),nodes=d.get("nodes"),obj=d.get("objective"),checked=sum(int(a) for a,_ in c),acc=sum(int(b) for _,b in c),rootfail=rf,rc=r.returncode)),file=open(OUT,"a"),flush=True)
print("end",flush=True)
