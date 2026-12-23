#!/bin/bash
# 候補 7 (カットプールの伝播) の時間の割合を gdb の標本で取る (perf がないため。cutprop.md の 1 節)。
# 使い方 (リポジトリの根で): bash analysis/datalayout_20261223/prof_cutprop.sh <出力の置き場> [問題...]
# 1T・種 1・120 秒・既定で解きながら、0.5 秒ごとに worker の全スレッドの道筋を拾う (analysis/det1tfg_20261222/prof/pmp.sh)
O=$1; shift
mkdir -p $O
touch .git/measuring
for p in "$@"; do
  M=$(ls .miplib_cache/$p.mps* | head -1)
  (env OPENBLAS_NUM_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_THREADS=1 python3 scripts/run_miplib_benchmark.py --worker-ours $M --time-limit 120 --threads 1 > $O/$p.out 2> $O/$p.err &)
  sleep 1
  pid=$(pgrep -f "worker-ours .miplib_cache/$p.mps" | head -1)
  bash analysis/det1tfg_20261222/prof/pmp.sh $pid 300 0.5 $O/$p.pmp
  while pgrep -f "worker-ours .miplib_cache/$p.mps" >/dev/null; do sleep 2; done
  echo "$p $(cut -c1-100 $O/$p.out)"
done
rm -f .git/measuring
