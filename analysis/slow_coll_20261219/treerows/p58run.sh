#!/bin/bash
# P58 600 秒の比べ (plan_p58.py の分担表) を 1T (分担 0)・4T (分担 1) の順に回す。止まったら同じコマンドで続きから
# リポジトリの根から: bash analysis/slow_coll_20261219/treerows/p58run.sh
set -u
cd "$(dirname "$0")/../../.."
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=/home/user/es_slow/python
D=analysis/slow_coll_20261219/treerows
GD=$(git rev-parse --git-dir); printf "pid %s\nwhat slow_coll treerows p58\n" $$ > "$GD/measuring"
for k in 0 1; do timeout ${TO:-6900} python3 analysis/lcgbank1t_20261210/run.py $k $D/shards_p58.json $D/res_p58_s$k.jsonl || break; done
rm -f "$GD/measuring"
echo all-done-p58
