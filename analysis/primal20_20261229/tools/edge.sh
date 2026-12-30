#!/bin/bash
# HEURSHARE の線 (E): 減った 2 走の種 2〜6 (rwrun.sh の後)
while kill -0 30874 2>/dev/null; do sleep 5; done
cd /home/user/p20; G=$(git -C /home/user/enomoto_solver rev-parse --absolute-git-dir)/measuring; printf 'pid %s\nwhat primal20 HEURSHARE edge\n' $$ > $G
export P20_PY=/home/user/p20/rw OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_TRACE_INC=1 ENOMOTO_MIP_HEUR_ROLE_VERBOSE=1 ENOMOTO_MIP_HEUR_TRIG_DEBUG=1 ENOMOTO_MIP_REORDER=0
run() { # 入力 腕 種
  local v="A=0"; [ $2 = hs ] && v="ENOMOTO_MIP_HEURSHARE=1"
  local n=ed_$1_$2_s$3; grep -q "^$n " ed.out 2>/dev/null && return
  env ENOMOTO_T_MIP_SEED=$3 $v timeout 420 python3 log2.py /home/user/p20/m58q/$1.mps 300 4 $n 2> logs/$n.log >> ed.out || echo "$n 落 $?" >> ed.out; gzip -f logs/$n.log; }
k=0; for s in 2 3 4 5 6; do for p in gen-ip054_q1 neos-1456979_q2; do if [ $(((k/2+k)%2)) = 0 ]; then run $p def $s; run $p hs $s; else run $p hs $s; run $p def $s; fi; k=$((k+1)); done; done
rm -f $G
