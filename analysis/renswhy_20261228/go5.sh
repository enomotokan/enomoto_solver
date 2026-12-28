#!/bin/bash
# 5 節: E7 診断。根のヒューリスティクスの枠と固定の上限を大きくして、当方の根の被約費用のサブ MIP をノードの上限 (500) まで回し、
# 1 ノードの重さの内訳を数える (止め方の案ではなく、数えるための形)
cd "$(dirname "$0")"
W=/home/user/es_hg2; C=/home/user/enomoto_solver/.miplib_cache
echo $$ > /home/user/enomoto_solver/.git/measuring
BIG="ENOMOTO_T_MIP_ROOTCAP_EACH_MIN=300 ENOMOTO_T_MIP_ROOTCAP_TOT=1000 ENOMOTO_T_MIP_ROOTCAP_TOT_TL=1 ENOMOTO_T_MIP_ROOTCAP_REM=1 ENOMOTO_T_MIP_SUBMIP_TIME_MAX=300"
for pe in "map14860-20:ENOMOTO_MIP_HEURGAP=d ENOMOTO_MIP_HEUR1T=r" "map18:ENOMOTO_MIP_HEURGAP=d ENOMOTO_MIP_HEUR1T=r" "neos-941313:"; do p=${pe%%:*}; o=${p}_E7
  [ -s logs2/$o.log.gz ] || env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_SUBMIP_VERBOSE=1 ENOMOTO_MIP_DEBUG_RHSTAT=1 ENOMOTO_T_MIP_SEED=1 $BIG ${pe#*:} \
     timeout 360 python3 $W/scripts/run_miplib_benchmark.py --worker-ours $C/$p.mps --time-limit 300 --threads 1 2>&1 | gzip > logs2/$o.log.gz
  echo "$o done $(date -u +%H:%M)"; done
rm -f /home/user/enomoto_solver/.git/measuring; echo GO5_DONE
