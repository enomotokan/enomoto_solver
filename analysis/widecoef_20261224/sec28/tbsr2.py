"""小さい項の直し (SMALL_TERM_RELAX 0 / 既定) の秒。P58 の道筋が変わって解ける問題のうち 1.09 倍を越えたものだけを新しい種 4〜9 で測り直す、直列、回ごとに種を変え腕の順を入れ替える: tbsr2.py 出力 版 回数"""
import sys,json,os,re,subprocess,math
S="/tmp/claude-0/s/690987479085/scratchpad"; R="/home/user/enomoto_solver"; out,lib,N=sys.argv[1],sys.argv[2],int(sys.argv[3])
ns="p200x1188c misc07 neos-960392 nu25-pr12 rout 30n20b8 mas76 noswot neos-911970 pk1 roll3000".split()
fo=open(out,"a"); T={}
P={"1":"neos-911970 30n20b8 roll3000".split(),"4":"pk1 neos-911970 30n20b8 mas76".split()}
for r in range(3,3+N):
    for th in "14":
        for n in P[th]:
            for v in ("01" if r%2==0 else "10"):
                e={k:x for k,x in os.environ.items() if not k.startswith("ENOMOTO_")}
                e.update(PYTHONPATH=f"{S}/{lib}/python",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS=th,ENOMOTO_MIP_LOG="1",ENOMOTO_T_MIP_SEED=str(r+1),ENOMOTO_MIP_PACKALNS="0")
                if v=="0": e["ENOMOTO_T_SMALL_TERM_RELAX"]="0"
                q=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",f"{R}/.miplib_cache/{n}.mps","--time-limit","300","--threads",th],env=e,capture_output=True,text=True,cwd="/")
                j=next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith("{")),{})
                it=(re.findall(r"lp_iters (\d+)",q.stderr) or [None])[-1]
                fo.write(json.dumps([n,th,r,v,j.get("status"),j.get("objective"),j.get("nodes"),it,j.get("time")])+"\n"); fo.flush(); T.setdefault((th,n),{}).setdefault(v,[]).append((j.get("time"),j.get("status"),j.get("objective")))
for th in "14":
    A=[]
    for (t,n),d in T.items():
        if t!=th: continue
        a,b=(math.exp(sum(math.log(x[0]) for x in d[v])/len(d[v])) for v in "01"); A.append(math.log(b/a))
        print(f"{th}T {n:20s} {a:7.2f} -> {b:7.2f} 比 {b/a:.3f} | 回ごと {' '.join('%.2f'%(y[0]/x[0]) for x,y in zip(d['0'],d['1']))} | 状態 {set(x[1] for v in d.values() for x in v)} 値の幅 {max(x[2] for v in d.values() for x in v)-min(x[2] for v in d.values() for x in v):.1e}")
    print(f"{th}T 全部",len(A),"幾何平均 %.3f"%math.exp(sum(A)/len(A)))
