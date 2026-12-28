#!/bin/bash
# 8 節: map のサブ MIP (h1.mps) の前処理の後の形を、HiGHS と当方の両方で書き出す。当方は既定と DFPROBE=1 (GGo5 の規則 20 の試作)。
# 置き場は /home/user/rw_pre/<問題>/ (大きいので repo には gz で写す)。版は /home/user/es_rw2。
set -u
W=/home/user/es_rw2; SUB=/home/user/rw_sub; O=/home/user/rw_pre; HD=/home/user/hdiag/src/highspy-1.16.1/b/hdiag
echo $$ > /home/user/enomoto_solver/.git/measuring
for p in map14860-20 map18; do
  mkdir -p $O/$p
  [ -s $O/$p/presolved.mps ] || HIGHS_SUBDIAG=1 HIGHS_SUBDUMP=$O/$p HIGHS_ROOTDUMP=1 OPENBLAS_NUM_THREADS=1 timeout 300 $HD $SUB/$p/h1.mps 20 1 > $O/$p/highs.log 2>&1
  for a in def dfp; do
    ex=""; [ $a = dfp ] && ex="ENOMOTO_MIP_DFPROBE=1"
    [ -s $O/$p/ours_$a.mps ] || env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED=$O/$p/ours_$a.mps $ex timeout 300 python3 $W/scripts/run_miplib_benchmark.py --worker-ours $SUB/$p/h1.mps --time-limit 20 --threads 1 > $O/$p/ours_$a.log 2>&1
  done
done
rm -f /home/user/enomoto_solver/.git/measuring; echo GO7_DONE
