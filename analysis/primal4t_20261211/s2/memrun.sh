#!/bin/bash
# 使い方: memrun.sh 印 問題 腕 種 [秒] [ENV=値…]  — logrun.py を回し、--worker-ours の RSS を 5 秒ごとに記録
tag=$1; shift
M=/tmp/claude-0/-home-user-enomoto-solver/2958d286-7684-596b-ba47-dea5ade0c837/scratchpad/mem/$tag.rss
cd /home/user/es_rel240c
timeout 1000 python analysis/primal4t_20261211/s2/logrun.py "$@" &
P=$!; t0=$(date +%s); : > $M
while kill -0 $P 2>/dev/null; do
  r=$(ps -eo rss,args | grep -- "--worker-ours" | grep -v grep | awk '{s+=$1} END{print s+0}')
  echo "$(( $(date +%s)-t0 )) $((r/1024))" >> $M; sleep 5
done
wait $P
sort -k2 -n $M | tail -1 | awk -v t=$tag '{print t, "peak MB", $2, "at", $1, "s"}'
