#!/bin/bash
# ROLEWOPEN の比べ: 同じ build、札の有無だけ、4T・300 秒・交互・直列
cd /home/user/p20; G=$(git -C /home/user/enomoto_solver rev-parse --absolute-git-dir)/measuring; printf 'pid %s\nwhat primal20 ROLEWOPEN\n' $$ > $G
export P20_PY=/home/user/p20/rw OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_TRACE_INC=1 ENOMOTO_MIP_HEUR_ROLE_VERBOSE=1 ENOMOTO_MIP_HEUR_TRIG_DEBUG=1 ENOMOTO_MIP_REORDER=0
run() { # 組 問題 腕 種
  local v="A=0" f=$2; [ $3 = rw ] && v="ENOMOTO_MIP_ROLEWOPEN=1"; [ $1 = p58 ] && f=/home/user/p20/m58/$2.mps.gz
  local n=rw_$1_$2_$3_s$4; grep -q "^$n " rw.out 2>/dev/null && return
  env ENOMOTO_T_MIP_SEED=$4 $v timeout 420 python3 log2.py $f 300 4 $n 2> logs/$n.log >> rw.out || echo "$n 落 $?" >> rw.out; gzip -f logs/$n.log; }
k=0; pair() { if [ $((k%2)) = 0 ]; then run $1 $2 def $3; run $1 $2 rw $3; else run $1 $2 rw $3; run $1 $2 def $3; fi; k=$((k+1)); }
for s in 1 2 3; do for p in $(cat rw16.txt); do pair p58 $p $s; done; done
rm -f $G
