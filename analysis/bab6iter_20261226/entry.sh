#!/bin/bash
# 純粋な LP の入口の札の切り分け (屑捨てつき、反復だけを見る、3 並列): entry.sh <作業木> <LP の置き場> <LP 名> <ログの置き場> 札=ENV,ENV ...
W=$1; L=$2; P=$3; O=$4; shift 4; A=$(cd $(dirname $0) && pwd)
one() { t=${1%%=*}; e=${1#*=}; env OPENBLAS_NUM_THREADS=1 ENOMOTO_LU_TINY_HS=1i ENOMOTO_LU_BTRAN_TINY=1 ENOMOTO_DEBUG_EXT_ITERS=1 ENOMOTO_DEBUG_PRESOLVE_SIZE=1 ${e//,/ } timeout 400 python3 $A/lpentry.py $W $L/$P.mps > $O/ent_${P}_${t}.log 2>&1
  echo "$P $t: $(grep -ho 'main_loop_iters=[0-9]*\|polish_iters=[0-9]*\|n_vars_out=.*' $O/ent_${P}_${t}.log | tr '\n' ' ') $(grep -h "^LPENTRY" $O/ent_${P}_${t}.log)"; }
export -f one; export W L P O A; printf '%s\n' "$@" | xargs -P 3 -I{} bash -c 'one "{}"'
