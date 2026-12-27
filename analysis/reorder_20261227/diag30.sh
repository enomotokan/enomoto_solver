#!/bin/bash
# 30n20b8: 前処理だけ回して (ENOMOTO_MIP_DIAG_PREDUMP)、PRELCG の回ごとに学べた単位節と、探りで固定した列の数を並びごとに数える (HEAD5 の依頼、② の区切り)
C=/home/user/enomoto_solver/.miplib_cache; O=/home/user/enomoto_solver/analysis/reorder_20261227/diag30.txt; S=/tmp/claude-0/s/146636746282/scratchpad
export OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 PYTHONPATH=/home/user/es_ro/python ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_THREADS=1
: > $O
run() { # 名前 mps [追加の環境変数]
  local n=$1 f=$2; shift 2
  env ENOMOTO_MIP_DIAG_PREDUMP=$S/pd_$n.txt "$@" timeout 300 python3 /home/user/es_ro/scripts/run_miplib_benchmark.py --worker-ours $f --time-limit 60 --threads 1 2> $S/pd_$n.err >/dev/null
  echo "== $n $*" >> $O
  grep -E 'PRELCG round [0-9]+: budget|PRELCG P: probing by the LCG engine|REORDER' $S/pd_$n.err | sed -E 's/\(probing share[^)]*\), //; s/; applied.*//' | cut -c1-260 >> $O
}
run x1 $C/30n20b8.mps
for s in 1 2 3 4 5 6; do run q$s $C/30n20b8__q$s.mps; done
run r $C/30n20b8__r.mps
run x1_REORDER_a $C/30n20b8.mps ENOMOTO_MIP_REORDER=a
for k in 1 2 3 4 5 6 7 8; do run x1_PREORDER_$k $C/30n20b8.mps ENOMOTO_MIP_DIAG_PREORDER=$k; done
