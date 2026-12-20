#!/bin/bash
# P58 600 秒の比べ (plan_p58.py の分担表) の分担 1 つだけを回す。止まったら同じコマンドで続きから
# リポジトリの根から: ES_PY=<TREEROWS 入りビルドの python 置き場> bash analysis/slow_coll_20261219/treerows/p58shard.sh <分担番号>
# (分担 0 = 1T は GGo5、分担 1 = 4T は Eug)
set -u
cd "$(dirname "$0")/../../.."
K=$1
for v in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $v; done
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${ES_PY:-/home/user/es_slow/python}
D=analysis/slow_coll_20261219/treerows
GD=$(git rev-parse --git-dir); printf "pid %s\nwhat slow_coll treerows p58 s%s\n" $$ $K > "$GD/measuring"
timeout ${TO:-6900} python3 analysis/lcgbank1t_20261210/run.py $K $D/shards_p58.json $D/res_p58_s$K.jsonl
rc=$?
rm -f "$GD/measuring"
echo "rc $rc (124 は時間切れ: 同じコマンドで続きから)"
