#!/bin/bash
# savsched1 などを 1 回解き、RSS を 2 秒ごとに時刻つきで記録する。リポジトリの根から:
#   bash analysis/savsched_oom_20261211/memrun.sh <問題> <秒> <スレッド> <タグ> [ENV=VAL ...]
# 出力: analysis/savsched_oom_20261211/logs/<タグ>.log (ソルバーのログ) と <タグ>.rss (経過秒 RSS_MB)
set -u
cd "$(dirname "$0")/../.."
P=$1; T=$2; N=$3; TAG=$4; shift 4
D=analysis/savsched_oom_20261211/logs; mkdir -p $D
export OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=${ENOMOTO_T_MIP_SEED:-1}
for kv in "$@"; do export "$kv"; done
python3 analysis/overrun_20261202/sq47/tsolve.py .miplib_cache/$P.mps $T $N > $D/$TAG.log 2>&1 &
pid=$!; t0=$(date +%s.%N); : > $D/$TAG.rss
while kill -0 $pid 2>/dev/null; do
  r=$(awk '/VmRSS/{print $2}' /proc/$pid/status 2>/dev/null)
  [ -n "$r" ] && echo "$(echo "$(date +%s.%N) - $t0" | bc) $((r/1024))" >> $D/$TAG.rss
  sleep 2
done
wait $pid; echo "rc=$?" >> $D/$TAG.rss
