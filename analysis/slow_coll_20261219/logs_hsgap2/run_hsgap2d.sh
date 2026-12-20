#!/bin/bash
# nsrand-ipx: 既存の試作で目的の行を等式に上げて z を消せるか (1T・600 秒)
W=/home/user/es_slow; D=/home/user/enomoto_solver/analysis/slow_coll_20261219/logs_hsgap2; P=$W/.miplib_cache/nsrand-ipx.mps
export OPENBLAS_NUM_THREADS=1
while pgrep -f "run_hsgap2[bc].sh" >/dev/null; do sleep 10; done
python3 $W/analysis/slow_coll_20261219/tsrun2.py $W $P 1 600 $D/nsrand-ipx_dualfree_t1.log ENOMOTO_AGG_DUALFREE_INEQ=1 > $D/nsrand-ipx_dualfree_t1.json
python3 $W/analysis/slow_coll_20261219/tsrun2.py $W $P 1 600 $D/nsrand-ipx_dualtight_t1.log ENOMOTO_MIP_DUAL_TIGHT_INEQ=1 > $D/nsrand-ipx_dualtight_t1.json
