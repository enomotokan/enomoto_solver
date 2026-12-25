import json,os,subprocess,sys,statistics as st
from math import log,exp
from pathlib import Path
W="/home/user/enomoto_solver"; S='/tmp/claude-0/s/879952414304/scratchpad/'; sys.path.insert(0,W+"/scripts"); import run_miplib_benchmark as rb
A={'C':('vC2',{}),'E':('vE',{}),'E-MIS':('vE',{'ENOMOTO_T_MIP_ORIGCHK_MIS':'0'}),'E-INW':('vE',{'ENOMOTO_T_PRESOLVE_INT_INWARD':'0'})}; K=list(A); R={k:[] for k in A}; f=str(rb.fetch('physiciansched6-2',Path(W)/".miplib_cache"))
for i in range(20):
    for k in K[i%4:]+K[:i%4]:
        v,x=A[k]; e={k:y for k,y in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=S+v+'/python',ENOMOTO_MIP_THREADS="4",OPENBLAS_NUM_THREADS="1",ENOMOTO_T_MIP_SEED=str(i%5+1),**x)
        r=subprocess.run([sys.executable,W+"/scripts/run_miplib_benchmark.py","--worker-ours",f,"--time-limit","60","--threads","4"],env=e,cwd="/",capture_output=True,text=True,errors="replace")
        d=json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1]); R[k].append((d['time'],d['nodes']))
for k in K:
    q=[log(a[0]/b[0]) for a,b in zip(R[k],R['C'])]; se=st.stdev(q)/len(q)**.5 if k!='C' else 0
    print(k,'比 %.3f [%.3f, %.3f]'%(exp(st.mean(q)),exp(st.mean(q)-2.09*se),exp(st.mean(q)+2.09*se)),'木に入った回',sum(a[1]>0 for a in R[k]),[(round(a),b) for a,b in R[k]])
print('PHEND')
