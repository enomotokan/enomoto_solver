"""80 節の版の P58 1T の答え・ノード数を、前の版 (../dropterm_20261229/path58N.txt の後の側) と比べ、解き直し (LPCHECK・EXCLUDE) が働いた回数を数える。path58V.py 版の python フォルダー 並列"""
import json,os,subprocess,sys,ast
from concurrent.futures import ThreadPoolExecutor
R="/home/user/enomoto_solver"; LIB=sys.argv[1]; C=R+"/.miplib_cache"; B="/tmp/claude-0/s/690987479085/scratchpad/bf/"
old={}
for l in open(B+"path58N.txt"):
    q=l.split(" | ")
    if len(q)>4: old[q[0]]=ast.literal_eval(q[3])
def one(n):
    e={k:w for k,w in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(PYTHONPATH=LIB,OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="1",ENOMOTO_MIP_LOG="1",ENOMOTO_DEBUG_LPCHECK="1")
    r=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",f"{C}/{n}.mps","--time-limit","60","--threads","1"],env=e,capture_output=True,text=True,errors="replace",cwd="/")
    q=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")),{}); y=(q.get("status"),q.get("nodes"),q.get("objective"))
    return n,"同じ" if y==old[n] else "違う",old[n],y,"LPCHECK",r.stderr.count("LPCHECK: doubtful"),"EXCLUDE",r.stderr.count("MIP: EXCLUDE")
with ThreadPoolExecutor(int(sys.argv[2])) as ex:
    for r in ex.map(one,sorted(old)): print(*r,sep=" | ",flush=True)
print("end")
