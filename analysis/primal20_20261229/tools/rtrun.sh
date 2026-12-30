#!/bin/bash
# HEURSHARE_RETRY の比べ: rtrun.sh 段 (pick: 腕選び / main 腕: 線 F・G・H)。4T・300 秒・交互・直列・両腕 REORDER=0
cd /home/user/p20; G=$(git -C /home/user/enomoto_solver rev-parse --absolute-git-dir)/measuring; printf 'pid %s\nwhat primal20 HEURSHARE_RETRY\n' $$ > $G
export P20_PY=/home/user/p20/rt OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_TRACE_INC=1 ENOMOTO_MIP_HEUR_ROLE_VERBOSE=1 ENOMOTO_MIP_HEUR_TRIG_DEBUG=1 ENOMOTO_MIP_REORDER=0
run() { # 組 mps 問題 腕 種
  local v="A=0"; [ $4 != def ] && v="ENOMOTO_MIP_HEURSHARE_RETRY=$4"
  local n=rt_$1_$3_$4_s$5; grep -q "^$n " rt.out 2>/dev/null && return
  env ENOMOTO_T_MIP_SEED=$5 $v timeout 420 python3 log2.py $2 300 4 $n 2> logs/$n.log >> rt.out || echo "$n 落 $?" >> rt.out; gzip -f logs/$n.log; }
k=0; pair() { if [ $((k%2)) = 0 ]; then run $1 $2 $3 def $5; run $1 $2 $3 $4 $5; else run $1 $2 $3 $4 $5; run $1 $2 $3 def $5; fi; k=$((k+1)); }
R=$PWD/mu/rococoB10-011000.mps.gz
if [ $1 = pick ]; then for s in 1 2; do run k $R rococoB10-011000 def $s; run k $R rococoB10-011000 r $s; run k $R rococoB10-011000 rb $s; done
else A=$2
  for s in 3 4; do for p in rococoB10-011000 b1c1s1 lotsize neos-5195221-niemur rmatr200-p5 tbfp-network neos-5107597-kakapo sp97ar momentum1 blp-ic98 var-smallemery-m6j6; do pair f $PWD/mu/$p.mps.gz $p $A $s; done; done
  for p in $(cat retry16.txt); do pair g $PWD/mu/$p.mps.gz $p $A 1; done
  for q in x1 q1 q2; do for p in $(cat p58.txt); do f=$PWD/m58/$p.mps.gz; [ $q != x1 ] && f=$PWD/m58q/${p}_$q.mps; pair $q $f $p $A 1; done; done
fi
rm -f $G
