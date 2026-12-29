#!/bin/bash
# HEURSHARE の選んでいない 24 問 + P58 の q1・q2: 同じ build、札の有無だけ、4T・300 秒・交互・直列
cd /home/user/p20; G=$(git -C /home/user/enomoto_solver rev-parse --absolute-git-dir)/measuring; printf 'pid %s\nwhat primal20 HEURSHARE unsel\n' $$ > $G
export P20_PY=/home/user/p20/rw OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_TRACE_INC=1 ENOMOTO_MIP_HEUR_ROLE_VERBOSE=1 ENOMOTO_MIP_HEUR_TRIG_DEBUG=1 ENOMOTO_MIP_REORDER=0
run() { # 組 mps 問題 腕
  local v="A=0"; [ $4 = hs ] && v="ENOMOTO_MIP_HEURSHARE=1"
  local n=un_$1_$3_$4; grep -q "^$n " un.out 2>/dev/null && return
  env ENOMOTO_T_MIP_SEED=1 $v timeout 420 python3 log2.py $2 300 4 $n 2> logs/$n.log >> un.out || echo "$n 落 $?" >> un.out; gzip -f logs/$n.log; }
k=0; pair() { if [ $((k%2)) = 0 ]; then run $1 $2 $3 def; run $1 $2 $3 hs; else run $1 $2 $3 hs; run $1 $2 $3 def; fi; k=$((k+1)); }
for p in $(cat unsel24.txt); do pair u /home/user/p20/mu/$p.mps.gz $p; done
for q in q1 q2; do for p in $(cat p58.txt); do pair $q /home/user/p20/m58q/${p}_$q.mps $p; done; done
rm -f $G
