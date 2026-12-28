#!/bin/bash
# 3 節: 前処理の対照。E3 (HiGHS の前処理後を当方で) が速いのは、前処理を 2 回かけたからか、HiGHS の前処理の中身か、並びの当たりかを分ける
#  E4own: 当方の前処理の後の問題 (ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED) を当方で
#  E4perm: HiGHS の前処理の後の問題を permute_mps.py (種 1) で並べ替えて当方で
cd "$(dirname "$0")"
W=/home/user/es_hg2; C=/home/user/enomoto_solver/.miplib_cache; SUB=/home/user/rw_sub
echo $$ > /home/user/enomoto_solver/.git/measuring
ours() { m=$1; t=$2; o=$3; shift 3
  [ -s logs2/$o.log.gz ] || env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=1 "$@" \
     timeout $((t+60)) python3 $W/scripts/run_miplib_benchmark.py --worker-ours $m --time-limit $t --threads 1 2>&1 | gzip > logs2/$o.log.gz
  echo "$o done $(date -u +%H:%M) $(zcat logs2/$o.log.gz | tail -1 | cut -c1-120)"; }
for p in neos-595904 neos-633273; do
  [ -s $SUB/$p/own.mps ] || ours $C/$p.mps 3 ${p}_dump ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED=$SUB/$p/own.mps
  ours $SUB/$p/own.mps 120 ${p}_E4own
  [ -s $SUB/$p/presolved_q1.mps ] || python3 ../frac_20261226/permute_mps.py $SUB/$p/presolved.mps $SUB/$p/presolved_q1.mps 1
  ours $SUB/$p/presolved_q1.mps 120 ${p}_E4perm
  ours $C/$p.mps 120 ${p}_E4orig
done
rm -f /home/user/enomoto_solver/.git/measuring
echo GO3_DONE
