#!/bin/bash
# neos-933562: 対称性の検出の上限を上げる (時間 0.3 -> 5 秒、手間の上限も大きく)。DEPDROP=0・軌道上限 8192 と組と、上限だけ (1T・600 秒)
W=/home/user/es_slow; D=/home/user/enomoto_solver/analysis/slow_coll_20261219/logs_hsgap2; P=$W/.miplib_cache/neos-933562.mps
export OPENBLAS_NUM_THREADS=1
while pgrep -f "run_hsgap2[bcd].sh" >/dev/null; do sleep 10; done
CAPS="ENOMOTO_T_MIP_SYM_TIME=5 ENOMOTO_T_MIP_PRESOLVE_WORK_SYM=1e9 ENOMOTO_T_MIP_PRESOLVE_WORK_SYM_LOG=1e10"
python3 $W/analysis/slow_coll_20261219/tsrun2.py $W $P 1 600 $D/neos-933562_dd0orbcap_t1.log ENOMOTO_MIP_DEPDROP=0 ENOMOTO_T_MIP_SYM_OF_SCHREIER_ORBIT=8192 $CAPS > $D/neos-933562_dd0orbcap_t1.json
python3 $W/analysis/slow_coll_20261219/tsrun2.py $W $P 1 600 $D/neos-933562_cap_t1.log $CAPS > $D/neos-933562_cap_t1.json
