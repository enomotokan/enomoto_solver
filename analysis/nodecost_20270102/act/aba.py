# 同じ .so で TREEFAST の w なし/ありを交互に: ab.py <結果> <回> <4T の秒> ; 1T は節の上限で CPU 秒、4T は秒の上限で節の数と CPU 秒
import json,os,resource,subprocess,sys
S="/tmp/claude-0/s/219374901752/scratchpad"; R="/home/user/enomoto_solver"; O,N,T4=sys.argv[1],int(sys.argv[2]),float(sys.argv[3])
open(R+"/.git/measuring","w").write(f"pid {os.getpid()}\nwhat nodecost ab\n")
W='''
import sys,time,json,resource
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
m=bh._read_our_model(Path(sys.argv[1]))[0]
t=time.perf_counter(); r=m.solve(None,False,float(sys.argv[3]),None,int(sys.argv[2]) or None,int(sys.argv[4]))
print(json.dumps(dict(status=r["status"],nodes=r["nodes"],obj=r["objective"],lb=r["best_bound"],t=time.perf_counter()-t,rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)))
'''
J1=[("gen-ip002",150000),("gen-ip054",150000),("mas74",150000),("mas76",60000),("pk1",100000),("neos-5107597-kakapo",1000),("graphdraw-domain",15000)]
J4=["gen-ip002","gen-ip054","mas74","traininstance2"]
def run(p,nl,tl,th,t,i):
    e={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1",PYTHONHASHSEED="0",PYTHONPATH=S+"/t2",ENOMOTO_T_MIP_SEED="1",ENOMOTO_MIP_TREEFAST=t)
    c0=resource.getrusage(resource.RUSAGE_CHILDREN)
    r=subprocess.run([sys.executable,"-c",W,f"{R}/.miplib_cache/{p}.mps",str(nl),str(tl),str(th)],env=e,capture_output=True,text=True,cwd="/")
    c1=resource.getrusage(resource.RUSAGE_CHILDREN)
    d=dict(p=p,th=th,arm=t,i=i,cpu=c1.ru_utime+c1.ru_stime-c0.ru_utime-c0.ru_stime,**json.loads(r.stdout.splitlines()[-1]))
    open(O,"a").write(json.dumps(d)+"\n")
for i in range(N):
    A=["pcrbzw","pcrbzwa"] if i%2==0 else ["pcrbzwa","pcrbzw"]
    for p,n in J1:
        for t in A: run(p,n,1e4,1,t,i)
    for p in J4:
        for t in A: run(p,0,T4,4,t,i)
os.remove(R+"/.git/measuring")
