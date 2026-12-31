# P58 を前処理だけ (節 0・根の LP の前で止める) で比べる: 前処理後の行・列・非零。札 (3 つとも) の切・入
import os,re,subprocess,sys
from concurrent.futures import ThreadPoolExecutor as P
S,X=sys.argv[1],sys.argv[2]; fs=sorted(f for f in os.listdir(S+"/p58") if f.endswith(".mps"))
W='/home/user/enomoto_solver/scripts/run_miplib_benchmark.py'
def one(a):
    f,t=a; v=str(t); env=dict(os.environ,PYTHONPATH=f"{S}/{X}",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_LOG="1",ENOMOTO_DEBUG_ROWERR="1",ENOMOTO_T_ROWERR_FIXED=v,ENOMOTO_T_ROWERR_INTROW=v,ENOMOTO_T_SHIFT_EXACT=v,ENOMOTO_T_ROWERR_BOUND=v,ENOMOTO_MIP_NODE_LIMIT="1",ENOMOTO_T_MIP_SEED="1")
    p=subprocess.run([sys.executable,W,"--worker-ours",f"{S}/p58/{f}","--time-limit","120","--threads","1"],env=env,capture_output=True,text=True,cwd="/",stdin=subprocess.DEVNULL); o=p.stdout+p.stderr
    pre=re.findall(r"MIP: presolve: rows \d+ -> (\d+), free columns \d+ -> (\d+), nonzeros \d+ -> (\d+)",o)
    fd=re.findall(r"MIP: root LP size: rows (\d+), free columns (\d+), nonzeros (\d+)",o); r=re.findall(r"MIP: root LP (\S+) \((\d+) iters",o)
    er=(len(re.findall(r"ROWERR_LP: row",o)),sum(map(int,re.findall(r"loosened the bounds of (\d+)",o)))); return f,t,pre[-1:] ,fd[:1],r[:1],er,(o[-200:] if p.returncode else "")
J=[(f,t) for f in fs for t in(0,1)]
with P(4) as ex: R={(r[0],r[1]):r[2:] for r in ex.map(one,J)}
d=0
for f in fs:
    a,b=R[f,0],R[f,1]
    if a[:3]!=b[:3]: d+=1; print("違う",f,"切",a,"入",b)
print("問題",len(fs),"違う",d,"大きさなし",sum(not R[f,1][1] for f in fs),"行を緩めた回数 切",{f[:-4]:R[f,0][3] for f in fs if any(R[f,0][3])},"入",{f[:-4]:R[f,1][3] for f in fs if any(R[f,1][3])}); [print(f,R[f,1][4]) for f in fs if R[f,1][4]]
