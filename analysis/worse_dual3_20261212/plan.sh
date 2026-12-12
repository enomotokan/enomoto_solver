#!/bin/bash
# worse_dual3 の計測 (リポジトリの根から: bash analysis/worse_dual3_20261212/plan.sh)。1. 当方 1T と HiGHS 1T を 1 本ずつ同時に (4 コアのうち 2 つ)。
# 2. 当方 4T を単独で。3. HiGHS 4T を単独で。止まったら、res.jsonl にある (問題, 腕, スレッド) を飛ばして続きから
set -u
cd "$(dirname "$0")/../.."
export OPENBLAS_NUM_THREADS=1
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
D=analysis/worse_dual3_20261212
P="neos-4763324-toguru traininstance6 neos-5195221-niemur netdiversion csched008"
todo() { for p in $P; do grep -q "\"problem\": \"$p\", \"arm\": \"$1\", \"threads\": \"$2\"" $D/res.jsonl 2>/dev/null || echo $p; done; }
run() { for p in $(todo $1 $2); do .venv/bin/python $D/run.py $1 $2 600 $p; done; }
run ours 1 & run highs 1 & wait
run ours 4
run highs 4
echo plan-done
