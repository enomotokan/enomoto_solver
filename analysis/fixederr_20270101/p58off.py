import subprocess,sys,os,re
from concurrent.futures import ThreadPoolExecutor as T
S=sys.argv[1]; W="/home/user/enomoto_solver/scripts/run_miplib_benchmark.py"; V=os.environ.get("NEWV","x14"); O=os.environ.get("OLDV","x8"); F=dict(x.split("=") for x in sys.argv[2:])
def one(f,x,off):
    e={**os.environ,**(F if off else {}),"PYTHONPATH":f"{S}/{x}","ENOMOTO_MIP_LOG":"1","ENOMOTO_MIP_NODE_LIMIT":"1","ENOMOTO_T_MIP_SEED":"1","OPENBLAS_NUM_THREADS":"1"}
    o=subprocess.run([sys.executable,W,"--worker-ours",f"{S}/p58/{f}","--time-limit","120","--threads","1"],env=e,capture_output=True,text=True,cwd="/",stdin=subprocess.DEVNULL); o=o.stdout+o.stderr
    return re.findall(r"free columns \d+ -> \d+, nonzeros \d+ -> \d+",o),re.findall(r"MIP: root LP (\S+) \((\d+) iters",o)
fs=sorted(os.listdir(S+"/p58")); d=0
with T(4) as t:
    for f,a,b in zip(fs,t.map(lambda f:one(f,V,1),fs),t.map(lambda f:one(f,O,0),fs)):
        if a!=b: d+=1; print("違う",f,a,b)
print("P58",len(fs),"違う",d)
