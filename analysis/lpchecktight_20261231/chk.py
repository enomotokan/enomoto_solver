# 検査の値だけを見る: 1 つ解き、LPCHECK の最初の行が出たら止める
import os,re,subprocess,sys,threading
V,f,tl,*kv=sys.argv[1:]; e={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO")}|dict(OPENBLAS_NUM_THREADS="1",PYTHONPATH=V,ENOMOTO_DEBUG_LPCHECK="1")|dict(x.split("=",1) for x in kv)
C='import sys,enomoto_solver as e\nM=e.Model();M.readModel(sys.argv[1]);M.solve(threads=1,lp_solver="ipm_crossover",time_limit=float(sys.argv[2]),log=False)'
p=subprocess.Popen([sys.executable,"-c",C,f,tl],env=e,stderr=subprocess.PIPE,stdout=subprocess.DEVNULL,text=True); r="行なし"
for l in p.stderr:
    if l.startswith("LPCHECK: first"): r=l.strip(); break
p.kill(); print(os.path.basename(f)[:-4],os.path.basename(os.path.dirname(f)),*kv,r,flush=True)
