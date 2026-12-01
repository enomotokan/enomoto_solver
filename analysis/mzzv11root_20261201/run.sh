#!/bin/bash
# mzzv11 の根の下界と再スタートの調べ (analysis/mzzv11root_20261201): 4 スレッドで解き、ログを logs/<問題>_<設定>_s<種>.log.gz に、結果の 1 行を runs.txt に。
# bash analysis/mzzv11root_20261201/run.sh 秒 問題 "種..." 設定... (設定: def | zh (zero-half を使う) | ia (aggregator で二値列も消す) | highs (HiGHS 1.15.1、random_seed=種))
# 同じ (問題, 設定, 種) のログがあれば飛ばす。ソルバーは同時に 1 つ。
cd "$(dirname "$0")/../.."
T=$1; p=$2; S=$3; shift 3
D=analysis/mzzv11root_20261201; L=$D/logs
mps=$(python -c "import sys; sys.path.insert(0,'scripts'); import run_miplib_benchmark as rb; from pathlib import Path; print(rb.fetch('$p', Path('.miplib_cache')))")
for s in $S; do
  for c in "$@"; do
    [ -f $L/${p}_${c}_s$s.log.gz ] && continue
    kind=ours; X=""
    case $c in def) ;; zh) X="ENOMOTO_MIP_NO_ZEROHALF=0";; ia) X="ENOMOTO_MIP_TREE2_INTAGG=1";; highs) kind=highs;; *) echo "unknown $c"; exit 1;; esac
    out=$(env $(env | grep -o '^ENOMOTO_[A-Z0-9_]*' | sed 's/^/-u /') ENOMOTO_MIP_THREADS=4 ENOMOTO_MIP_LOG=1 ENOMOTO_BENCH_HIGHS_LOG=1 ENOMOTO_T_MIP_SEED=$s ENOMOTO_BENCH_HIGHS_OPT=random_seed=$s $X \
      python scripts/run_miplib_benchmark.py --worker-$kind $mps --time-limit $T --threads 4 2> $L/${p}_${c}_s$s.log)
    echo "$out" >> $L/${p}_${c}_s$s.log
    echo "$p $c s$s | $(echo "$out" | grep '^{' | tail -1)" | tee -a $D/runs.txt
    gzip -f $L/${p}_${c}_s$s.log
  done
done
