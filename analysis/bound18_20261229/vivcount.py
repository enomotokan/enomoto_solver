"""(先に g++ -O2 -o viv viv.cpp、環境変数 VIV_BIN で場所を渡す) 節の強化が何問で当てはまるかを数える: python3 vivcount.py 秒 出力.jsonl 問題...
HiGHS の前処理の後の問題で、全 0-1 列を 1 と仮定する伝播を (対照) 強めた節を戻さない / (強化) 戻す の 2 つの腕で回し、固定の数・落とした項・節の数・秒を書く。"""
import os, sys, subprocess, time, json
from mlib import *
VIV=os.environ.get("VIV_BIN","/tmp/claude-0/s/353909970205/scratchpad/viv2"); TL=float(sys.argv[1]); cl=lambda x:max(-1e9,min(1e9,float(x)))
for p in sys.argv[3:]:
    r=dict(p=p); t0=time.time()
    try:
        h=load(p); h.setOptionValue("time_limit",60.0); h.presolve(); g=highspy.Highs(); g.setOptionValue("output_flag",False); g.passModel(h.getPresolvedLp()); a=arrays(g); r.update(n=int(a['n']),t_pre=round(time.time()-t0,1))
        if a['n']>0:
            R=rows_of(a); B=(a['integ']==1)&(a['lb']>=0)&(a['ub']<=1); use=[i for i,(c,v) in enumerate(R) if len(c) and B[c].all()]; r.update(bin=int(B.sum()),rows=len(use))
            fx=[j for j in range(a['n']) if B[j] and a['lb'][j]==a['ub'][j]]
            s="\n".join([f"{a['n']} {len(use)+len(fx)}"]+[f"{len(R[i][0])} {cl(a['rl'][i])} {cl(a['ru'][i])} "+" ".join(f"{j} {x:.12g}" for j,x in zip(R[i][0].tolist(),R[i][1])) for i in use]+[f"1 {a['lb'][j]} {a['ub'][j]} {j} 1" for j in fx])
            for arm,no in (("ref","1"),("viv","0")):
                q=subprocess.run([VIV,"5",no,str(TL)],input=s,capture_output=True,text=True); L=[l.split() for l in q.stdout.splitlines()]; st=[w for w in L if w[0]=='S']
                r[arm]=dict(inf=any(w[0]=='INFEASIBLE' for w in L),fix=int(st[-1][4]) if st else None,drop=sum(int(w[2]) for w in st),pass_=len(st),stop=int(st[-1][5]) if st else None,t=float(st[-1][6]) if st else None)
                r["cl"]=int(q.stderr.split()[1]) if q.stderr.startswith("節") else None
    except Exception as e: r["err"]=repr(e)[:200]
    open(sys.argv[2],"a").write(json.dumps(r)+"\n"); print(r,flush=True)
