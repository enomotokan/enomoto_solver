# ログの時間以外が同じか: path.py 作業木A:PENTIER 作業木B:PENTIER TL スレッド 問題... (PENTIER を省けば環境変数なし = その木の既定)。P = 前処理の中の試し (PENTIER P) の行の数
import sys,subprocess,os,re,json
from concurrent.futures import ThreadPoolExecutor
A,B,TL,TH,*P=sys.argv[1:]; sys.path.insert(0,"/home/user/enomoto_solver/analysis/gapnow_20261223/vbcount"); sys.argv=[sys.argv[0],"1"]
import vbcount as V
def run(a,m):
    w,v=a.split(":"); e=dict(os.environ,OPENBLAS_NUM_THREADS="1",PYTHONPATH=f"/home/user/{w}/python",ENOMOTO_MIP_LOG="1"); e.pop("ENOMOTO_MIP_PENTIER",None)
    if v: e["ENOMOTO_MIP_PENTIER"]=v
    q=subprocess.run([sys.executable,"/home/user/enomoto_solver/analysis/pentier_20261224/w.py",str(m),TL,TH],env=e,capture_output=True,text=True,cwd="/",errors="replace")
    r=json.loads(q.stdout.strip().split("\n")[-1]); inc=[tuple(re.search(r"new incumbent (\S+) at node (\d+)",l).groups()) for l in q.stderr.splitlines() if "MIP: new incumbent" in l]
    pt=[re.sub(r" \([\d.]+s\)$","",l) for l in q.stderr.splitlines() if "MIP: PENTIER:" in l]
    return r,inc,pt,sum("MIP: PENTIER P:" in l for l in q.stderr.splitlines())
def go(p):
    m,_=V.fetch(p); a,b=run(A,m),run(B,m); k=("status","objective","bound","nodes"); s=[x[0][y] for x in(a,b) for y in k]
    print(p,"同じ" if s[:4]==s[4:] and a[1:3]==b[1:3] else "違う",s,"解の列",a[1]==b[1],len(a[1]),len(b[1]),"試し",a[2]==b[2],len(a[2]),"P",a[3],b[3],"秒",round(a[0]["time"],1),round(b[0]["time"],1),"viol",a[0].get("viol"),b[0].get("viol"),flush=True)
with ThreadPoolExecutor(int(os.environ.get("JOBS","2"))) as ex: list(ex.map(go,P))
