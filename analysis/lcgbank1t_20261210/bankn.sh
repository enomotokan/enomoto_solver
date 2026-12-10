#!/bin/bash
# 引数: 設定の並び (問題 DET1T 種 秒) を標準入力から、LCGBANK の値を $@ で
cd /home/user/enomoto_solver
while read p d s t; do
 for b in "$@"; do
  r=$(ENOMOTO_MIP_LCGBANK=$b ENOMOTO_MIP_DET1T=$d ENOMOTO_MIP_LCGTK_DIAG=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=$s timeout $((t*3+60)) python scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$p.mps --time-limit $t --threads 1 2>&1 | python3 -c '
import json,sys
s=0;n=0;res=None;nd=""
for l in sys.stdin:
    if l.startswith("LCGTK"): s+=float(l.split()[2]); n+=1
    elif "LCGBANK node:" in l: nd=l.split("k hist")[1].strip()[:200]
    elif l.startswith("{\"status"): d=json.loads(l); res=(d["status"],d["nodes"],round(d["time"],1),d.get("objective"))
print(res,"lcg",n,round(s,1),"|",nd)')
  echo "$p $d s$s $b $r"
 done
done
