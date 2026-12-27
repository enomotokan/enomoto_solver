"""tests/data/lp_bugs/wide_mip_*.txt を解き、正しい値 (vals.txt) と比べる。使い方: PYTHONPATH=版 repro.py スレッド 回数 [名前…]"""
import sys,os
from collections import Counter
from enomoto_solver import Model
D=os.path.dirname(os.path.abspath(__file__)); th,rep=int(sys.argv[1]),int(sys.argv[2])
inf=float("inf"); bad=0
for l in open(D+"/vals.txt"):
    name,z=l.split(); z=float(z)
    if sys.argv[3:] and name not in sys.argv[3:]: continue
    L=open(f"{D}/lp/{name}.txt").read().split("\n"); n,m=map(int,L[0].split()); c=Counter()
    for k in range(rep):
        M=Model(); x=[]; co=[]
        for q in L[1:n+1]:
            t=q.split(); lo,up,cc=map(float,t[:3]); co.append(cc)
            x.append(M.add_variable(int if len(t)>3 else float,lo,up))
        for q in L[n+1:n+1+m]:
            t=q.split(); lo,up=float(t[0]),float(t[1]); e=sum(float(t[4+2*i])*x[int(t[3+2*i])] for i in range(int(t[2])))
            if lo==up: M.add_constraint(e==lo)
            else:
                if lo>-inf: M.add_constraint(e>=lo)
                if up<inf: M.add_constraint(e<=up)
        M.set_objective(sum(a*b for a,b in zip(co,x)))
        s=M.solve(threads=th,mip_rel_gap=0.0,time_limit=30.0); st=s.status
        if st=="optimal": c["正" if abs(s.objective-z)<=1e-6*abs(z) else f"誤 {s.objective:.6f}"]+=1
        elif st=="infeasible": c["誤 実行不能"]+=1
        else: c[st]+=1
    w=sum(v for k,v in c.items() if k[0]=="誤"); bad+=w>0
    print(name,f"{th}T",dict(c),flush=True)
print(f"誤答の出た種 {bad} ({th}T)")
