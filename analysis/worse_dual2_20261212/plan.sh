#!/bin/bash
# worse_dual2 の計測 (リポジトリの根から: bash analysis/worse_dual2_20261212/plan.sh)。worse_dual3 の plan.sh と同じ形:
# 問題ごとに 1. 当方 1T と HiGHS 1T を同時に (4 コアのうち 2 つ)、2. 当方 4T を単独で、3. HiGHS 4T を単独で。
# 止まったら、res.jsonl にある (問題, 腕, スレッド) を飛ばして続きから
set -u
cd "$(dirname "$0")/../.."
export OPENBLAS_NUM_THREADS=1
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
D=analysis/worse_dual2_20261212
P="${P:-nexp-150-20-8-5 sct2 rail507 rococoC10-001000 csched007 brazil3 neos-4954672-berkel milo-v12-6-r2-40-1}"
done1() { grep -q "\"problem\": \"$1\", \"arm\": \"$2\", \"threads\": \"$3\"" $D/res.jsonl 2>/dev/null; }
one() { done1 $1 $2 $3 || python $D/run.py $2 $3 600 $1; }
for p in $P; do
  one $p ours 1 & one $p highs 1 & wait
  one $p ours 4
  one $p highs 4
done
echo plan-done
