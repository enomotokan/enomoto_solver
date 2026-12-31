import subprocess,sys,os,time,json
R="/home/user/p20";p,tl=sys.argv[1],sys.argv[2]
M="/home/user/enomoto_solver/.git/measuring";open(M,"w").write(f"pid {os.getpid()}\nwhat primal20 cpu\n")
e={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO_")};e.update(OPENBLAS_NUM_THREADS="1",ENOMOTO_T_MIP_SEED="21",ENOMOTO_MIP_REORDER="0",ENOMOTO_MIP_LOG="1")
lg=open(f"{R}/rl/cpu_{p}.log","w");q=subprocess.Popen([sys.executable,"/home/user/enomoto_solver/analysis/verdiff_20261231/tools/w.py",R+"/e7src",f"{R}/mps/{p}.mps.gz",tl,"4"],env=e,cwd="/",stdout=lg,stderr=lg)
t0=time.time();pr=None;out=open(f"{R}/rl/cpu_{p}.tsv","w")
while q.poll() is None:
    try:u=open(f"/proc/{q.pid}/stat").read().rsplit(")",1)[1].split();c=(int(u[11])+int(u[12]))/os.sysconf("SC_CLK_TCK")
    except Exception:break
    n=time.time()-t0
    if pr:out.write(f"{n:.0f}\t{(c-pr[1])/(n-pr[0]):.2f}\n");out.flush()
    pr=(n,c);time.sleep(10)
os.path.exists(M) and os.unlink(M)
