"""双対の確かめの手間 (直列、秒): 同じ版で ENOMOTO_T_FAST_FINISH_DUAL=0/1 を交互に。道筋が同じ問題だけの比を見る。tb.py 出力 版 回数"""
import sys,json,os,re,subprocess,math
S="/tmp/claude-0/s/690987479085/scratchpad"; R="/home/user/enomoto_solver"; out,lib,N=sys.argv[1],sys.argv[2],int(sys.argv[3])
ns=[]
for l in open(S+"/fa/p58b.jsonl"):
    k,d=json.loads(l)
    if d["base"]["status"]=="optimal" and 1.5<d["base"]["time"]<75 and k not in ns: ns.append(k)
fo=open(out,"a"); T={}
for r in range(N):
    for n in ns:
        for v in ("01" if r%2==0 else "10"):
            e={k:x for k,x in os.environ.items() if not k.startswith("ENOMOTO_")}
            e.update(PYTHONPATH=f"{S}/{lib}/python",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="1",ENOMOTO_MIP_LOG="1",ENOMOTO_T_MIP_SEED="1",ENOMOTO_MIP_PACKALNS="0",ENOMOTO_T_FAST_FINISH_DUAL=v)
            q=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",f"{R}/.miplib_cache/{n}.mps","--time-limit","200","--threads","1"],env=e,capture_output=True,text=True,cwd="/")
            j=next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith("{")),{})
            it=(re.findall(r"lp_iters (\d+)",q.stderr) or [None])[-1]
            fo.write(json.dumps([n,r,v,j.get("status"),j.get("objective"),j.get("nodes"),it,j.get("time")])+"\n"); fo.flush(); T.setdefault(n,{}).setdefault(v,[]).append((j.get("time"),j.get("nodes"),it))
L=[]
for n,d in T.items():
    a,b=(min(x[0] for x in d[v]) for v in "01"); s=d["0"][0][1:]==d["1"][0][1:]
    print(f"{n:22s} 切 {a:.2f} 入 {b:.2f} 比 {b/a:.3f} {'同じ' if s else '道筋が違う'}")
    if s: L.append(math.log(b/a))
print("道筋が同じ",len(L),"問の幾何平均",math.exp(sum(L)/len(L)))
