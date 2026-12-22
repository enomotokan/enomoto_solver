#!/bin/bash
# neos-933562: HiGHS の対称性なし、当方の DEPDROP=0、DEPDROP=0 + 軌道上限 8192 (1T・600 秒、1 本ずつ)
W=/home/user/es_slow; D=/home/user/enomoto_solver/analysis/slow_coll_20261219/logs_hsgap2; P=$W/.miplib_cache/neos-933562.mps
export OPENBLAS_NUM_THREADS=1
(cd / && ENOMOTO_BENCH_HIGHS_LOG=1 ENOMOTO_BENCH_HIGHS_OPT=mip_detect_symmetry=false python3 $W/scripts/run_miplib_benchmark.py --worker-highs $P --time-limit 600 --threads 1 > $D/neos-933562_highs_nosym_t1.out 2>&1)
python3 $W/analysis/slow_coll_20261219/tsrun2.py $W $P 1 600 $D/neos-933562_dd0_t1.log ENOMOTO_MIP_DEPDROP=0 > $D/neos-933562_dd0_t1.json
python3 $W/analysis/slow_coll_20261219/tsrun2.py $W $P 1 600 $D/neos-933562_dd0orb_t1.log ENOMOTO_MIP_DEPDROP=0 ENOMOTO_T_MIP_SYM_OF_SCHREIER_ORBIT=8192 > $D/neos-933562_dd0orb_t1.json
