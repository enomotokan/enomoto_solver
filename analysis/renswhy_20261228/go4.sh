#!/bin/bash
# 4 節: E5 候補 (退化した双対): ENOMOTO_MIP_HEURGAP=d (HiGHS の computeBasicDegenerateDuals と同じく、基底で境界に張り付いた整数列の θ を候補に) + HEUR1T=r
cd "$(dirname "$0")"
W=/home/user/es_hg2; C=/home/user/enomoto_solver/.miplib_cache
echo $$ > /home/user/enomoto_solver/.git/measuring
for p in map14860-20 map18 neos-4359986-taipa; do o=${p}_E5
  [ -s logs2/$o.log.gz ] || env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_SUBMIP_VERBOSE=1 ENOMOTO_MIP_DEBUG_RHSTAT=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_HEURGAP=d ENOMOTO_MIP_HEUR1T=r \
     timeout 210 python3 $W/scripts/run_miplib_benchmark.py --worker-ours $C/$p.mps --time-limit 150 --threads 1 2>&1 | gzip > logs2/$o.log.gz
  echo "$o done $(date -u +%H:%M)"; done
rm -f /home/user/enomoto_solver/.git/measuring; echo GO4_DONE
