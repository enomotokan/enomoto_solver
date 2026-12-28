#!/bin/bash
# 1 節: 10 問 (×1、1T。当方は種 1、HiGHS は hgap2 と同じ既定の種 0) を、当方 (版 45834bedd4、/home/user/es_hg2) のサブ MIP の診断つきと、
# HiGHS 1.16.1 の診断版 (rootsubmip_20261227/subdiag.patch、深さ 1 のサブ MIP を MPS に書き出す) で 1 本ずつ順に流す
cd "$(dirname "$0")"
W=/home/user/es_hg2; HD=/home/user/hdiag/src/highspy-1.16.1/b/hdiag; C=/home/user/enomoto_solver/.miplib_cache; SUB=/home/user/rw_sub
echo $$ > /home/user/enomoto_solver/.git/measuring
for pt in neos-595904:60 neos-633273:60 berlin:60 neos-4359986-taipa:120 neos-933562:200 neos-941313:200 neos-555424:200 neos-555343:250 map14860-20:200 map18:200; do
  p=${pt%:*}; t=${pt#*:}
  [ -s logs/${p}_highs.log.gz ] || { mkdir -p $SUB/$p; HIGHS_SUBDIAG=1 HIGHS_SUBDUMP=$SUB/$p OPENBLAS_NUM_THREADS=1 timeout $((t+60)) $HD $C/$p.mps $t 0 2>&1 | gzip > logs/${p}_highs.log.gz; }
  [ -s logs/${p}_ours.log.gz ] || env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_SUBMIP_VERBOSE=1 ENOMOTO_MIP_DEBUG_RHSTAT=1 ENOMOTO_T_MIP_SEED=1 \
     timeout $((t+60)) python3 $W/scripts/run_miplib_benchmark.py --worker-ours $C/$p.mps --time-limit $t --threads 1 2>&1 | gzip > logs/${p}_ours.log.gz
  echo "$p done $(date -u +%H:%M)"
done
rm -f /home/user/enomoto_solver/.git/measuring
echo GO1_DONE
