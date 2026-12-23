#!/bin/bash
# 候補 7 (カットプールの伝播) の時間の割合 (cutprop.md の 1 節)。診断 ENOMOTO_MIP_DIAG_CUTPROP で伝播の秒を数える (perf がないため)。
# 使い方 (リポジトリの根で): bash analysis/datalayout_20261223/diag_cutprop.sh <出力> <時間の上限> [問題...]。1T・種 1・既定・ログあり
O=$1; TL=$2; shift 2
touch .git/measuring
for p in "$@"; do
  M=$(ls .miplib_cache/$p.mps* | head -1)
  env OPENBLAS_NUM_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_DIAG_CUTPROP=1 python3 scripts/run_miplib_benchmark.py --worker-ours $M --time-limit $TL --threads 1 > /tmp/cp_$$.out 2> /tmp/cp_$$.err
  t=$(python3 -c "import json;d=json.load(open('/tmp/cp_$$.out'));print(d['status'],round(d['time'],2),d['nodes'])")
  echo "$p $t $(grep -o 'DIAG_CUTPROP: .*' /tmp/cp_$$.err | tail -1)" | tee -a $O
done
rm -f .git/measuring /tmp/cp_$$.out /tmp/cp_$$.err
