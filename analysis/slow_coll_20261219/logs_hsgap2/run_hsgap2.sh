#!/bin/bash
# nsrand-ipx・neos-933562 を先端 (es_slow) と HiGHS 1.16.1 で 1T・600 秒、ログつきで 1 本ずつ回す
W=/home/user/es_slow; D=/home/user/enomoto_solver/analysis/slow_coll_20261219/logs_hsgap2
export OPENBLAS_NUM_THREADS=1
for p in nsrand-ipx neos-933562; do
  python3 $W/analysis/slow_coll_20261219/tsrun2.py $W $W/.miplib_cache/$p.mps 1 600 $D/${p}_ours_t1.log > $D/${p}_ours_t1.json
  (cd / && ENOMOTO_BENCH_HIGHS_LOG=1 python3 $W/scripts/run_miplib_benchmark.py --worker-highs $W/.miplib_cache/$p.mps --time-limit 600 --threads 1 > $D/${p}_highs_t1.out 2>&1)
done
