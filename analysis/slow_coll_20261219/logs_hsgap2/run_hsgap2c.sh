#!/bin/bash
# nsrand-ipx: 最適値 51200 を打ち切り値で与え (51199.5)、証明だけの時間を見る (元の形と z を消した形、1T・600 秒)
W=/home/user/es_slow; D=/home/user/enomoto_solver/analysis/slow_coll_20261219/logs_hsgap2
export OPENBLAS_NUM_THREADS=1
while pgrep -f run_hsgap2b.sh >/dev/null; do sleep 10; done
python3 $W/analysis/slow_coll_20261219/tsrun2.py $W $W/.miplib_cache/nsrand-ipx.mps 1 600 $D/nsrand-ipx_cut_t1.log ENOMOTO_MIP_CUTOFF=51199.5 > $D/nsrand-ipx_cut_t1.json
python3 $W/analysis/slow_coll_20261219/tsrun2.py $W /tmp/claude-0/s/908074410726/scratchpad/hsgap2/nsrand-ipx_sub.mps 1 600 $D/nsrand-ipx_sub_cut_t1.log ENOMOTO_MIP_CUTOFF=51199.5 > $D/nsrand-ipx_sub_cut_t1.json
