#!/bin/bash
# 既定化の前の確かめの計測: 先端の版で 既定 (HEURSHARE) と =0 を、P58 4T の元の並び × 種 3 と、良くなった 3 問 × 種 3 で。4T・300 秒・交互・直列
cd /home/user/p20; G=$(git -C /home/user/enomoto_solver rev-parse --absolute-git-dir)/measuring; printf 'pid %s\nwhat primal20 HEURSHARE default\n' $$ > $G
export P20_PY=/home/user/p20/dd OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_TRACE_INC=1 ENOMOTO_MIP_HEUR_ROLE_VERBOSE=1 ENOMOTO_MIP_HEUR_TRIG_DEBUG=1 ENOMOTO_MIP_REORDER=0
run() { # 組 mps 問題 腕
  local v="A=0"; [ $4 = def ] && v="ENOMOTO_MIP_HEURSHARE=0"
  local n=dd_$1_$3_$4; grep -q "^$n " dd.out 2>/dev/null && return
  env ENOMOTO_T_MIP_SEED=3 $v timeout 420 python3 log2.py $2 300 4 $n 2> logs/$n.log >> dd.out || echo "$n 落 $?" >> dd.out; gzip -f logs/$n.log; }
k=0; pair() { if [ $((k%2)) = 0 ]; then run $1 $2 $3 def; run $1 $2 $3 hs; else run $1 $2 $3 hs; run $1 $2 $3 def; fi; k=$((k+1)); }
for p in blp-ic98 momentum1 var-smallemery-m6j6; do pair u $PWD/mu/$p.mps.gz $p; done
for p in $(cat p58.txt); do pair p $PWD/m58/$p.mps.gz $p; done
rm -f $G
