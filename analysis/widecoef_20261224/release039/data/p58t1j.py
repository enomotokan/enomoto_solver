"""0.3.8 (libR) と直しの版 (libJ) を P58 の 4T・60 秒・直列で比べる。問題ごとに順を入れ替える。p58t38.py 出力 [問題の置き場]"""
import json,os,subprocess,sys
S="/tmp/claude-0/s/690987479085/scratchpad/"; R="/home/user/enomoto_solver"; out=sys.argv[1]; C=sys.argv[2] if len(sys.argv)>2 else R+"/.miplib_cache"
P=set(open(S+"bf/p58c1.txt").read().split()); done={tuple(json.loads(l)[:2]) for l in open(out)} if os.path.exists(out) else set()
with open(out,"a") as f:
    for i,n in enumerate(sorted(P)):
        for a in ("libR","libJ") if i%2 else ("libJ","libR"):
            if (n,a) in done: continue
            e={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=S+a+"/python",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="1")
            r=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",f"{C}/{n}.mps","--time-limit","60","--threads","1"],env=e,capture_output=True,text=True,errors="replace",cwd="/")
            q=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")),{}); f.write(json.dumps([n,a,q.get("status"),q.get("time"),q.get("objective"),q.get("nodes")])+"\n"); f.flush()
print("end")
