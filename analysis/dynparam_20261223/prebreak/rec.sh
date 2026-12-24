#!/bin/bash
# 前処理の内訳 (HEAD5 の依頼 2026-12-23): 前処理が 2 秒以上かかる 10 問を perf record (cpu-clock 999 Hz、フレームポインタの鎖) で解く。
# 版はフレームポインタ付きで作った /home/user/es_prof (baf0de026 の src)。1T・種 1。perf.data は scratch に置き、コミットしない。
# 使い方: bash rec.sh <perf.data の置き場> <問題:秒> ...
set -u
P=$(ls /usr/lib/linux-tools/*/perf | head -1); OUT=$1; shift
CACHE=/home/user/es_coll/.miplib_cache
for a in "$@"; do p=${a%%:*}; tl=${a##*:}
  env $(env | grep -o '^ENOMOTO_[A-Z_0-9]*' | sed 's/^/-u /') PYTHONPATH=/home/user/es_prof/python ENOMOTO_T_MIP_SEED=1 OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_WORKCOUNT_DIAG=1 \
    $P record -F 999 -g --call-graph fp -o $OUT/pre_$p.data -- python3 /home/user/es_prof/scripts/run_miplib_benchmark.py --worker-ours $CACHE/$p.mps --time-limit $tl --threads 1 2> $OUT/pre_$p.err > /dev/null
  echo "$p $(grep -m1 'WCDIAG presolve' $OUT/pre_$p.err)"
done
