"""240 問 (rel240e の problems.json) のうち、根の LP の前で wide_range (前処理後の問題) が真の数。1T、60 秒、札 2。確かめた LP の数・うち結論なし・状態も出す"""
import json,os,subprocess,sys,re
from concurrent.futures import ThreadPoolExecutor
S="/tmp/claude-0/s/690987479085/scratchpad"; R="/home/user/enomoto_solver"
def run(n):
    e={k:w for k,w in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=f"{S}/libw/python",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="1",ENOMOTO_MIP_LOG="1",ENOMOTO_T_MIP_NODEINF="2")
    try: r=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",f"{S}/mps240/{n}.mps","--time-limit","60","--threads","1"],env=e,capture_output=True,text=True,errors="replace",cwd="/",timeout=200)
    except subprocess.TimeoutExpired: return n,"切れた"
    w=re.findall(r"WIDEDIAG (\w+)",r.stderr); q=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")),{})
    return n,(w[0] if w else "根の前"),(re.findall(r"checked with a fresh LP (\d+) no conclusion (\d+)",r.stderr) or [None])[-1],q.get("status"),r.returncode
with ThreadPoolExecutor(3) as ex:
    for r in ex.map(run,json.load(open(R+"/analysis/rel240e_20261218/problems.json"))["all"]): print(*r,sep=" | ",flush=True)
print("end")
