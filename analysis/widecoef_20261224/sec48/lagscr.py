"""LAGDD=3 が 1T で働く問題の選別 (数だけを見る。秒は使わない): lagscr.py 版/python 結果.jsonl 秒 mps…"""
import json,os,re,subprocess,sys
from concurrent.futures import ThreadPoolExecutor as T
LIB,OUT,SEC=sys.argv[1:4]; R="/home/user/enomoto_solver"
def one(m):
    e={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=LIB,OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="1",ENOMOTO_MIP_LOG="1",ENOMOTO_T_MIP_LAGDD="3")
    r=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",m,"--time-limit",SEC,"--threads","1"],env=e,capture_output=True,text=True,errors="replace",cwd="/")
    d=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")),{}); c=re.findall(r"LAGDD: node bounds below the rounding checked in double-double (\d+), accepted (\d+)",r.stderr)
    print(json.dumps(dict(m=os.path.basename(m),status=d.get("status"),nodes=d.get("nodes"),checked=sum(int(a) for a,_ in c),acc=sum(int(b) for _,b in c),rootfail=len(re.findall("ROOTFAIL",r.stderr)),seen=len(c),rc=r.returncode)),file=open(OUT,"a"),flush=True)
with T(4) as x: list(x.map(one,sys.argv[4:]))
print("end")
