"""68 節の 6 つの札で P58 の道筋が変わるか: 同じ版で札 6 つを切 (以前の動き) と入 (既定) にし、秒を除いた印字の初めて違う行と、答え・ノード数を出す
(60 秒、秒の比べではない)。path58.py 版の python フォルダー [並列]"""
import json,os,re,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
R="/home/user/enomoto_solver"; LIB=sys.argv[1]; ns=[]
OFF=dict(ENOMOTO_T_DUALEQ_ABS="1",ENOMOTO_T_FORCING_WHOLE="0",ENOMOTO_T_AXPY_KEEP="1",ENOMOTO_T_DOUBLETON_TERM_RANGE="1",ENOMOTO_T_COEF_TIGHTEN_EXACT="0",ENOMOTO_T_MIP_INT_ROWERR="7",ENOMOTO_T_IMPLIED_ROUND="0")
C=os.environ.get("CACHE",R+"/.miplib_cache")
for x in json.load(open(R+"/analysis/turia_20261225/jobs5.json"))[:68]:
    if x[0] not in ns: ns.append(x[0])
def run(n,off):
    e={k:w for k,w in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(PYTHONPATH=LIB,OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="1",ENOMOTO_MIP_LOG="1",**(OFF if off else {}))
    r=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",f"{C}/{n}.mps","--time-limit","60","--threads","1"],env=e,capture_output=True,text=True,errors="replace",cwd="/")
    q=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")),{})
    return [re.sub(r"\d+(\.\d+)?(e-?\d+)? ?(ms|s|%|MB|GB)\b|\d+(\.\d+)?%|t \d+\.\d+","T",l) for l in r.stderr.splitlines()],(q.get("status"),q.get("nodes"),q.get("objective"))
def one(n):
    (a,x),(b,y)=run(n,True),run(n,False); k=next((i for i in range(min(len(a),len(b))) if a[i]!=b[i]),min(len(a),len(b)))
    return n,"同じ" if x==y else "違う",x,y,k,len(a),len(b),(a[k][:140] if k<len(a) else ""),(b[k][:140] if k<len(b) else "")
with ThreadPoolExecutor(int(sys.argv[2]) if len(sys.argv)>2 else 4) as ex:
    for r in ex.map(one,ns): print(*r,sep=" | ",flush=True)
print("end")
