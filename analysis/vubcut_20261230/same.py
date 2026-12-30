"""変更前の版と環境変数なしの新しい版の道筋の一致、新しい版の m・mc の 2 回の一致 (1T・種 1・200 節点)"""
import json,os,re,subprocess,sys,concurrent.futures as cf
S=os.environ["VERS"];R="/home/user/enomoto_solver"
PS="p200x1188c gt2 dcmulti fiber qiu h80x6320d khb05250 neos-4954672-berkel pg lotsize".split()
sys.path.insert(0,R+"/scripts");import run_miplib_benchmark as rb;from pathlib import Path
[rb.fetch(p,Path(R)/".miplib_cache") for p in PS]
def one(j):
    p,v,a,k=j;e={x:y for x,y in os.environ.items() if not x.startswith("ENOMOTO_")}
    e.update(PYTHONPATH=f"{S}/{v}",OPENBLAS_NUM_THREADS="1",ENOMOTO_T_MIP_SEED="1",ENOMOTO_MIP_LOG="1",ENOMOTO_MIP_NODE_LIMIT="200")
    if a: e["ENOMOTO_MIP_VBCUT"]=a
    q=subprocess.run([sys.executable,R+"/analysis/rel240g_20261228/worker.py","ours",f"{R}/.miplib_cache/{p}.mps","600","1","1e-4"],cwd="/",env=e,capture_output=True,text=True)
    if q.returncode: return j,("crash",q.stderr[-300:])
    r=json.loads(q.stdout.splitlines()[-1]);t=re.findall(r"TICKS cpu \S+ total (\d+)",q.stderr)
    return j,(r["objective"],r["bound"],r["nodes"],t[-1:])
J=[(p,v,a,k) for p in PS for v,a,k in (("py_base","",0),("py_v1","",0),("py_v1","mc",0),("py_v1","mc",1))]
with cf.ThreadPoolExecutor(4) as ex: X=dict(ex.map(one,J))
for p in PS: print(p,"前=後",X[p,"py_base","",0]==X[p,"py_v1","",0],"mc 2 回",X[p,"py_v1","mc",0]==X[p,"py_v1","mc",1],X[p,"py_v1","",0],X[p,"py_v1","mc",0])
