"""gfd の確かめ: 使えるメモリの値だけを変えて、同じ版 (es_rel240g_mem)・4T・種 3 つを交互に回す"""
# 2026-12-28、rel240g の README「気づいた点」の gfd の表の元。S (作業用の場所) と M (MIPLIB の mps) は自分の台に合わせる。
import json, os, re, subprocess, sys, time
S="/tmp/claude-0/s/511212765635/scratchpad/gfd"; A="/home/user/enomoto_solver/analysis/rel240g_20261228"; M=S+"/gfd.mps"
open("/home/user/enomoto_solver/.git/measuring","w").write("gfd")
try:
  for sd in (1,2,3):
    for cap in ((16000,10000) if sd%2 else (10000,16000)):
      e=dict(os.environ,PYTHONPATH="/home/user/es_rel240g_mem/python",OPENBLAS_NUM_THREADS="1",ENOMOTO_T_MIP_SEED=str(sd),ENOMOTO_T_MIP_MEMCAP_MB=str(cap),ENOMOTO_MIP_LOG="1"); [e.pop(k) for k in list(e) if k=="ENOMOTO_MIP_DET1T"]
      L=f"{S}/s{sd}_{cap}.log"
      with open(L,"w") as f: p=subprocess.Popen([sys.executable,A+"/worker.py","ours",M,"600","4","0.0001"],stdout=subprocess.PIPE,stderr=f,env=e,text=True); o,_=p.communicate()
      t=open(L).read(); pk=0
      r=json.loads(o.splitlines()[-1]) if o.strip() else {"status":"crash","rc":p.returncode}
      print(sd,cap,r.get("status"),round(r.get("time") or -1,1),"nodes",r.get("nodes"),r.get("objective"),"| MEMCAP行",len(re.findall("MEMCAP",t)),"| PRBCLQ",[l[:170] for l in t.splitlines() if "PRBCLQ" in l][-3:],flush=True)
finally: os.remove("/home/user/enomoto_solver/.git/measuring")
