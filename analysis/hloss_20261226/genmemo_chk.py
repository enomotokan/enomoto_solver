# 突き合わせ (GENMEMO=c): 覚えを使えた向きも作り直し、空・手間が同じか。違えば止まる
import subprocess,os,sys
S="/tmp/claude-0/s/787853446234/scratchpad"
for t in ("1","4"):
    for p in sys.argv[1:]:
        e={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO_")}
        e.update(OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS=t,ENOMOTO_T_MIP_SEED="2",ENOMOTO_MIP_LOG="1",ENOMOTO_MIP_GENMEMO="c",PYTHONPATH=S+"/gm/python")
        r=subprocess.run(["python3",S+"/gm/scripts/run_miplib_benchmark.py","--worker-ours",f"/home/user/enomoto_solver/.miplib_cache/{p}.mps","--time-limit","40","--threads",t],env=e,cwd="/",capture_output=True,text=True)
        g=[l for l in r.stderr.splitlines() if "GENMEMO" in l]
        print(t,p,"panic" if "panicked" in r.stderr or "GENMEMO check" in r.stderr else "ok",g[-1] if g else "-",flush=True)
