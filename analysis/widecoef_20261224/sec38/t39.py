"""P58 の秒 (直列): 同じ版で ENOMOTO_T_MIP_NODEINF=1 と 3 (既定)。問題ごとに 2 つを続けて (順は問題ごとに入れ替え)。t39.py スレッド 秒 出力。途中から続けられる。最後の組 = 確かめた LP の数・うち結論なし"""
import sys,json,os,subprocess,re
S="/tmp/claude-0/s/690987479085/scratchpad"; R="/home/user/enomoto_solver"; T,TL,out=sys.argv[1:4]
ns=[]
for x in json.load(open(R+"/analysis/turia_20261225/jobs5.json"))[:68]:
    if x[0] not in ns: ns.append(x[0])
if os.environ.get("ONLY"): ns=os.environ["ONLY"].split(",")
done={tuple(json.loads(l)[:2]) for l in open(out)} if os.path.exists(out) else set()
for i,n in enumerate(ns):
    for a in ("1","3")[::1 if i%2 else -1]:
        if (n,a) in done: continue
        e={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO_")}
        e.update(PYTHONPATH=f"{S}/libq/python",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS=T,ENOMOTO_MIP_LOG="1",ENOMOTO_T_MIP_NODEINF=a)
        r=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",f"{R}/.miplib_cache/{n}.mps","--time-limit",TL,"--threads",T],env=e,capture_output=True,text=True,errors="replace",cwd="/")
        q=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")),{})
        f=lambda p:(re.findall(p,r.stderr) or [None])[-1]
        open(out,"a").write(json.dumps([n,a,q.get("status"),q.get("time"),q.get("nodes"),f(r"lp_iters (\d+)"),q.get("objective"),q.get("bound"),f(r"checked with a fresh LP (\d+) no conclusion (\d+)")])+"\n")
print("end")
