"""68 節の 7 つの札の前 (切) と後 (入) を P58 の 4T・60 秒・直列で 1 回ずつ。問題ごとに順を入れ替える。p58t4.py 版の python フォルダー 出力"""
import json,os,subprocess,sys
R="/home/user/enomoto_solver"; LIB,out=sys.argv[1:3]; P=set(open("/tmp/claude-0/s/690987479085/scratchpad/bf/p58.txt").read().split())
OFF=dict(ENOMOTO_T_DUALEQ_ABS="1",ENOMOTO_T_FORCING_WHOLE="0",ENOMOTO_T_AXPY_KEEP="1",ENOMOTO_T_DOUBLETON_TERM_RANGE="1",ENOMOTO_T_COEF_TIGHTEN_EXACT="0",ENOMOTO_T_MIP_INT_ROWERR="7",ENOMOTO_T_IMPLIED_ROUND="0")
done={tuple(json.loads(l)[:2]) for l in open(out)} if os.path.exists(out) else set()
with open(out,"a") as f:
    for i,n in enumerate(sorted(P)):
        for a in ("切","入") if i%2 else ("入","切"):
            if (n,a) in done: continue
            e={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=LIB,OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="4",**(OFF if a=="切" else {}))
            r=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",f"{R}/.miplib_cache/{n}.mps","--time-limit","60","--threads","4"],env=e,capture_output=True,text=True,errors="replace",cwd="/")
            q=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")),{}); f.write(json.dumps([n,a,q.get("status"),q.get("time"),q.get("objective"),q.get("nodes")],ensure_ascii=False)+"\n"); f.flush()
print("end")
