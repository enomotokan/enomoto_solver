"""実行不能な種で、行を 1 本だけ緩めて HiGHS で点を作り、その点が前処理のどの段から破れなしに見えるか (= どこで行が緩んだか) を出す。
使い方: python3 relaxrow.py 種 緩める幅"""
import sys,os,subprocess
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,os.path.join(HERE,'../../scripts')); import mip_fuzz_bigm as F
s=int(sys.argv[1]); d=float(sys.argv[2]); lp=F.gen(s); lo,up,c,it,rows,rl,ru=lp
for k in range(len(rows)):
    if len(rows[k])<3: continue
    q=(lo,up,c,it,rows,[l-d*(i==k) for i,l in enumerate(rl)],[u+d*(i==k) for i,u in enumerate(ru)])
    st,z,x=F.highs(q,True)
    if not x: continue
    x=[float(round(v)) if i else v for v,i in zip(x,it)]
    vs=[(i,max(l-sum(v*x[j] for j,v in r),sum(v*x[j] for j,v in r)-u)) for i,(r,l,u) in enumerate(zip(rows,rl,ru))]
    print('緩めた行',k,'目的',z,'破れ',[(i,round(v,3)) for i,v in vs if v>1e-7],x[:5])
    if any(v>1e-7 and i!=k for i,v in vs): continue
    e=dict(os.environ,ENOMOTO_DEBUG_PRESOLVE_WITNESS=",".join(map(repr,x)),ENOMOTO_MIP_LOG="1")
    p=subprocess.run(["timeout","2",sys.executable,os.path.join(HERE,"one.py"),str(s)],env=e,capture_output=True,text=True,errors="ignore")
    prev=None; ctx=[]
    for L in (p.stdout+p.stderr).split("\n"):
        if L.startswith("WITNESS"):
            key=L.split(":",1)[1]
            if key!=prev: print('  ',L[:200])
            prev=key
        elif prev and L.startswith("MIP: presolve") and 'VBLIFT' not in L: print('      ..',L[:140])
        if 'EARLYHEUR' in L: break
