"""手元の MIPLIB の問題で VUBAGG がまとめる列の数を拾う (前処理の入口だけ見て止める)"""
import subprocess,sys,re,os,glob
from concurrent.futures import ThreadPoolExecutor
S="/tmp/claude-0/s/879952414304/scratchpad"
W=S+"/hb4/scripts/run_miplib_benchmark.py"
def f(p):
    e=dict(os.environ,PYTHONPATH=S+"/v36a/python",ENOMOTO_MIP_LOG="1",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="1")
    try: r=subprocess.run([sys.executable,W,"--worker-ours",p,"--time-limit","1","--threads","1"],env=e,capture_output=True,text=True,timeout=200)
    except subprocess.TimeoutExpired: return p,'timeout'
    m=re.findall(r"VUBAGG (\d+) columns",r.stderr); return os.path.basename(p),m[:3]
with ThreadPoolExecutor(4) as ex:
    for p,m in ex.map(f,sorted(glob.glob("/home/user/enomoto_solver/.miplib_cache/*.mps"))):
        if m!=['0']: print(p,m,flush=True)
