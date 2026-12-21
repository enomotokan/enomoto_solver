#!/bin/bash
# P58 600 秒の比べ (plan_p58.py の分担表) の分担 1 つだけを回す。止まったら同じコマンドで続きから
# リポジトリの根から: ES_PY=<TREEROWS 入りビルドの python 置き場> bash analysis/slow_coll_20261219/treerows/p58shard.sh <分担番号>
# (分担 0 = 1T は GGo5、分担 1 = 4T は Eug)。abc の表は TAG=abc (shards_p58abc.json → res_p58abc_s<分担>.jsonl、1T は Ewwj・4T は Gzxc)
# bc と abc の表は TAG=bc (shards_p58bc.json → res_p58bc_s<分担>.jsonl、分担 0・1 = 1T の前半・後半、2・3 = 4T の前半・後半。ES_PY はそれぞれの台の主の作業木の python/)
set -u
cd "$(dirname "$0")/../../.."
K=$1
for v in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $v; done
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${ES_PY:-/home/user/es_slow/python}
D=analysis/slow_coll_20261219/treerows
GD=$(git rev-parse --git-dir); printf "pid %s\nwhat slow_coll treerows p58 s%s\n" $$ $K > "$GD/measuring"
timeout ${TO:-6900} python3 analysis/lcgbank1t_20261210/run.py $K $D/shards_p58${TAG:-}.json $D/res_p58${TAG:-}_s$K.jsonl
rc=$?
rm -f "$GD/measuring"
echo "rc $rc (124 は時間切れ: 同じコマンドで続きから)"
