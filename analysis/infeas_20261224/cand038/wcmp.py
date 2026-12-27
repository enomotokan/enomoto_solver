"""lp_fuzz_wide mip の種を 1 問ごとに新しいプロセスで解き、状態と値を jsonl に書く (前の求解の影響を避ける)。
使い方: PYTHONPATH=版 wcmp.py 出力 スレッド 始 終 並列"""
import sys,os,json,subprocess
from concurrent.futures import ThreadPoolExecutor
if sys.argv[1]=="one":
    sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),"../../../scripts")); import lp_fuzz_wide as W
    p=W.gen(int(sys.argv[2]),True)
    if sys.argv[3]=="h": r=[W.highs(p,False),W.highs(p,True)]
    else:
        os.environ["ENOMOTO_MIP_THREADS"]=sys.argv[3]; st,o,x=W.ours(p); r=[st,o,W.viol(p,x,1e-6) if x else None]
    print("ONE "+json.dumps(r)); sys.exit()
out,t,a,b,j=sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4]),int(sys.argv[5])
def f(s):
    try: o=subprocess.run([sys.executable,__file__,"one",str(s),t],capture_output=True,text=True,timeout=120).stdout
    except subprocess.TimeoutExpired: o=""
    l=[x for x in o.split("\n") if x.startswith("ONE ")]
    return s,json.loads(l[-1][4:]) if l else ["crash",None,None]
with ThreadPoolExecutor(j) as ex, open(out,"w") as fo:
    for s,r in ex.map(f,range(a,b)): fo.write(json.dumps([s,r])+"\n")
