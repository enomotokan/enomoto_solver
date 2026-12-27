"""lp_fuzz_wide mip の種を 1 問ごとに新しいプロセスで解き、状態と値を jsonl に書く (前の求解の影響を避ける)。
使い方: PYTHONPATH=版 wcmp.py 出力 スレッド 始 終 並列"""
import sys,os,json,subprocess
from concurrent.futures import ThreadPoolExecutor
def raw(p,x):
    """返した点そのもの (丸めない) の違反の最大: [境界, 行, 整数性, 行の違反 ÷ (1e-6 + 1e-9 |右辺|) の最大]"""
    lo,up,it,c,rows=p; b=r=q=0.0
    for v,l,u in zip(x,lo,up): b=max(b,l-v,v-u)
    n=max([abs(v-round(v)) for v,i in zip(x,it) if i] or [0.0])
    for t,l,u in rows:
        import math; a=math.fsum(v*x[j] for j,v in t)
        for d,z in ((l-a,l),(a-u,u)):
            if d>0: r=max(r,d); q=max(q,d/(1e-6+1e-9*abs(z)))
    return [b,r,n,q]
if sys.argv[1]=="one":
    sys.path.insert(0,"/home/user/es_mg/scripts"); import lp_fuzz_wide as W
    p=W.gen(int(sys.argv[2]),True)
    if sys.argv[3]=="h": r=[W.highs(p,False),W.highs(p,True)]
    else:
        os.environ["ENOMOTO_MIP_THREADS"]=sys.argv[3]; st,o,x=W.ours(p); r=[st,o,W.viol(p,x,1e-6) if x else None, raw(p,x) if x else None]
    print("ONE "+json.dumps(r)); sys.exit()
out,t,a,b,j=sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4]),int(sys.argv[5])
def f(s):
    try: o=subprocess.run([sys.executable,__file__,"one",str(s),t],capture_output=True,text=True,timeout=120).stdout
    except subprocess.TimeoutExpired: o=""
    l=[x for x in o.split("\n") if x.startswith("ONE ")]
    return s,json.loads(l[-1][4:]) if l else ["crash",None,None]
with ThreadPoolExecutor(j) as ex, open(out,"w") as fo:
    for s,r in ex.map(f,range(a,b)): fo.write(json.dumps([s,r])+"\n")
