#!/bin/bash
# mech.sh 問題 秒 設定... : 1 スレッドで種 1〜3、REFAC_BAL の設定ごとに解き、ログ (MIP_LOG + LUCLOCK_LOG) を logs/ に残す。済んだ回は飛ばす
# 設定: k (既定)・kr (再分解は k、ticks の LU は既定の見積り)・0 (外す)
D=$(cd $(dirname $0); pwd); W=$(cd $D/../..; pwd); p=$1; tl=$2; shift 2
mps=$(cd $W && python -c "import sys;sys.path.insert(0,'scripts');import run_miplib_benchmark as rb;from pathlib import Path;print(rb.fetch('$p',Path('.miplib_cache')))")
for c in "$@"; do for s in ${SEEDS:-1 2 3}; do
  o=$D/logs/${p}_${c}_s$s; [ -s $o.out ] && continue
  ( cd $W; ENOMOTO_LU_REFAC_BAL=$c ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_LOG=1 ENOMOTO_SIMPLEX_LUCLOCK_LOG=1 ENOMOTO_T_LUCLOCK_LOG_MIN_ITERS=200 \
    timeout -s KILL $((tl+120)) python scripts/run_miplib_benchmark.py --worker-ours $mps --time-limit $tl --threads 1 > $o.out 2> $o.err )
  echo "$p $c s$s $(cat $o.out | head -c 160)"
done; done
