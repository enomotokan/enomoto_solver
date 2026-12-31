# 1 つを最後まで解き、状態・目的値・壁時計と LPCHECK の行を出す
import os,subprocess,sys,time
V,f,tl,*kv=sys.argv[1:]; e={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO")}|dict(OPENBLAS_NUM_THREADS="1",PYTHONPATH=V,ENOMOTO_DEBUG_LPCHECK="1")|dict(x.split("=",1) for x in kv)
C='import sys,enomoto_solver as e\nM=e.Model();M.readModel(sys.argv[1]);s=M.solve(threads=1,lp_solver="ipm_crossover",time_limit=float(sys.argv[2]),log=False)\nprint("R",s.status,repr(s.objective))'
t=time.time(); p=subprocess.run([sys.executable,"-c",C,f,tl],env=e,capture_output=True,text=True)
print(*f.split("/")[-2:],*kv,"壁時計 %.1f"%(time.time()-t)); print("  "+"\n  ".join([l for l in (p.stdout+p.stderr).splitlines() if l.startswith(("R ","LPCHECK","Traceback")) or "Error" in l]),flush=True)
