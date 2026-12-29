#!/bin/bash
cd /home/user/p20; G=$(git -C /home/user/enomoto_solver rev-parse --absolute-git-dir)/measuring; printf 'pid %s\nwhat primal20 E5\n' $$ > $G
export OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_TRACE_INC=1 ENOMOTO_MIP_HEUR_ROLE_VERBOSE=1 ENOMOTO_MIP_HEUR_TRIG_DEBUG=1
run() { # 問題 腕 種
  local v=""; [ $2 = mu0 ] && v="ENOMOTO_T_MIP_HEUR_MU_STAGNANT=0 ENOMOTO_T_MIP_HEUR_MU_PRIMAL=0"
  env ENOMOTO_T_MIP_SEED=$3 $v timeout 420 python3 log1.py $1 300 4 e5_$1_$2_s$3 2> logs/e5_$1_$2_s$3.log >> e5.out || echo "e5_$1_$2_s$3 落 $?" >> e5.out; }
k=0
for s in 1 2; do for p in 50v-10 leo2 brazil3 nexp-150-20-8-5 neos-3216931-puriri proteindesign122trx11p8 radiationm18-12-05 sing326; do
  if [ $((k%2)) = 0 ]; then run $p def $s; run $p mu0 $s; else run $p mu0 $s; run $p def $s; fi; k=$((k+1)); done; done
rm -f $G
