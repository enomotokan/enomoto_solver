"""秒の比べ (1T、直列)。腕: off = 33 節の直しを切る、on = 既定、v3 = 連続列にも丸めの誤差 (道筋が変わる mas76 だけ)。t34.py 出力 秒"""
import sys,json,os,subprocess
S="/tmp/claude-0/s/690987479085/scratchpad"; R="/home/user/enomoto_solver"; out,TL=sys.argv[1],int(sys.argv[2])
A=dict(off=dict(ENOMOTO_T_CUT_RHS_NOISE="0",ENOMOTO_T_ROWERR_BOUNDROW="0"),on={},v3=dict(ENOMOTO_T_MIP_INT_ROWERR="3"))
for s in "123":
    for n in ("mas76","mas74","supportcase26"):
        o=["off","on"]+(["v3"] if n=="mas76" else [])
        if s=="2": o.reverse()
        for a in o:
            e={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO_")}
            e.update(PYTHONPATH=f"{S}/libz/python",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="1",ENOMOTO_T_MIP_SEED=s,**A[a])
            r=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",f"{R}/.miplib_cache/{n}.mps","--time-limit",str(TL),"--threads","1"],env=e,capture_output=True,text=True,cwd="/")
            q=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")),{})
            l=[n,s,a,q.get("status"),q.get("time"),q.get("nodes"),q.get("objective"),q.get("bound")]; print(*l,flush=True); open(out,"a").write(json.dumps(l)+"\n")
