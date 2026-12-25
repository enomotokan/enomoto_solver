"""FEASABS と ROWERR の秒 (直列): tb3.py 出力 版 回数。腕 0=既定 1=FEASABS 3=+ROWERR_FOLD+ROWERR_LP"""
import sys,json,os,re,subprocess,math
S="/tmp/claude-0/s/690987479085/scratchpad"; R="/home/user/enomoto_solver"; out,lib,N=sys.argv[1],sys.argv[2],int(sys.argv[3])
ns=[]
for l in open(S+"/fa/p58b.jsonl"):
    k,d=json.loads(l)
    if d["base"]["status"]=="optimal" and 1.5<d["base"]["time"]<75 and k not in ns: ns.append(k)
fo=open(out,"a"); T={}
for r in range(N):
    for n in ns:
        for v in ("013" if r%2==0 else "310"):
            e={k:x for k,x in os.environ.items() if not k.startswith("ENOMOTO_")}
            e.update(PYTHONPATH=f"{S}/{lib}/python",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="1",ENOMOTO_MIP_LOG="1",ENOMOTO_T_MIP_SEED="1",ENOMOTO_MIP_PACKALNS="0",**({} if v=="0" else dict(ENOMOTO_T_MIP_FEASABS="1") if v=="1" else dict(ENOMOTO_T_MIP_FEASABS="1",ENOMOTO_T_ROWERR_FOLD="1",ENOMOTO_T_MIP_ROWERR_LP="1")))
            q=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",f"{R}/.miplib_cache/{n}.mps","--time-limit","200","--threads","1"],env=e,capture_output=True,text=True,cwd="/")
            j=next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith("{")),{})
            it=(re.findall(r"lp_iters (\d+)",q.stderr) or [None])[-1]
            fo.write(json.dumps([n,r,v,j.get("status"),j.get("objective"),j.get("nodes"),it,j.get("time")])+"\n"); fo.flush(); T.setdefault(n,{}).setdefault(v,[]).append((j.get("time"),j.get("nodes"),it))
for w in "13":
    L=[];A=[]
    for n,d in T.items():
        a,b=(min(x[0] for x in d[v]) for v in ("0",w)); s=d["0"][0][1:]==d[w][0][1:]; A.append(math.log(b/a))
        print(f"腕 {w} {n:22s} {a:.2f} -> {b:.2f} 比 {b/a:.3f} {'同じ' if s else '道筋が違う'}")
        if s: L.append(math.log(b/a))
    print("腕",w,"全部",len(A),math.exp(sum(A)/len(A)),"道筋が同じ",len(L),math.exp(sum(L)/len(L)))
