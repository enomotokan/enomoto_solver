"""samepath_n の 4 つの違いの中身: 最初の CUTSTOP まで走らせ、ループの始めからの手間・LP の値・行・止まる所を比べる (求解の始めからの手間 total_tk は別に出す)"""
import json, os, re, signal, subprocess, sys
R="/home/user/enomoto_solver"
def run(wt,p,tl,**e):
    env={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO_")}|dict(OPENBLAS_NUM_THREADS="1",PYTHONPATH=wt+"/python",ENOMOTO_MIP_LOG="1",ENOMOTO_MIP_CUTSTOP_LOG="1",ENOMOTO_T_MIP_SEED="1",**e)
    q=subprocess.Popen([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",f"{R}/.miplib_cache/{p}.mps","--time-limit",str(tl),"--threads","1"],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=env,text=True,errors="replace",start_new_session=True)
    tk,tot,st=[],[],None
    for l in q.stdout:
        if l.startswith("CUTTK"): tk.append(re.sub(r" total_tk.*","",l.strip())); tot.append(int(re.search(r"total_tk (\d+)",l)[1]))
        if l.startswith("CUTSTOP"): c=json.loads(l[8:]); st=(c["reason"],c["rounds"],c["obj1"],c["ncuts"],c["tk_loop"]); break
    if q.poll() is None: os.killpg(q.pid,signal.SIGKILL)
    q.wait(); return tk,st,tot
O,N="/home/user/es_cp","/home/user/es_cn"
for p,tl in (("snp-02-004-104",300),("thor50dday",200)):
    a,b=run(O,p,tl),run(N,p,tl); c,d=(run(N,p,tl,ENOMOTO_MIP_CUTPROG="n") for _ in range(2))
    for nm,x,y in (("切 = 前",a,b),("n の 2 回",c,d)): print(p,nm,"ループ同じ:",x[0]==y[0] and x[1]==y[1],"ラウンド",len(x[0]),x[1][:2],"始めの手間の差 (秒)",round((x[2][0]-y[2][0])*1e-9,3),flush=True)
a,b=run(O,"thor50dday",200),run(O,"thor50dday",200); print("thor50dday 前の版どうし","ループ同じ:",a[:2]==b[:2],"始めの手間の差 (秒)",round((a[2][0]-b[2][0])*1e-9,3)); print("LOOPPATH_DONE")
