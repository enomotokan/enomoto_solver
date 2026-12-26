"""main の P58 の秒 (直列): libm4 = 0.3.4、libm6 = 0.3.5 の束。問題ごとに 2 版を続けて (順は問題ごとに入れ替え)。t35.py スレッド 秒 出力。途中から続けられる。ONLY=名前,… で絞る"""
import sys,json,os,subprocess
S="/tmp/claude-0/s/690987479085/scratchpad"; R="/home/user/enomoto_solver"; T,TL,out=sys.argv[1:4]
ns=[]
for x in json.load(open(R+"/analysis/turia_20261225/jobs5.json"))[:68]:
    if x[0] not in ns: ns.append(x[0])
if os.environ.get("ONLY"): ns=os.environ["ONLY"].split(",")
done={tuple(json.loads(l)[:2]) for l in open(out)} if os.path.exists(out) else set()
for i,n in enumerate(ns):
    for a in ("libm4","libm6")[::1 if i%2 else -1]:
        if (n,a) in done: continue
        e={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO_")}
        e.update(PYTHONPATH=f"{S}/{a}/python",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS=T,ENOMOTO_MIP_LOG="1")
        r=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",f"{R}/.miplib_cache/{n}.mps","--time-limit",TL,"--threads",T],env=e,capture_output=True,text=True,errors="replace",cwd="/")
        q=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")),{})
        import re; it=(re.findall(r"lp_iters (\d+)",r.stderr) or [None])[-1]
        open(out,"a").write(json.dumps([n,a,q.get("status"),q.get("time"),q.get("nodes"),it,q.get("objective"),q.get("bound"),r.returncode])+"\n")
print("end")
