#!/bin/bash
# 根のカットの数え (proofcmp 8.4 節): bash run.sh 問題... → <問題>_<腕>.log.gz (ROOTCUTS と進みと結果の行) と res.txt
# 腕 def は主の作業木の build、rkd は /home/user/es_rkd (FcsJ の下書き + 同じ診断) の build。1T・600 秒・種 1、ふだんの解き方
cd "$(dirname "$0")/../../.."
D=analysis/proofcmp_20261222/rootcuts
for p in "$@"; do for a in def rkd; do
  [ -f $D/${p}_$a.log.gz ] && continue
  if [ $a = rkd ]; then PP=/home/user/es_rkd/python; else PP=; fi
  r=$(env ${PP:+PYTHONPATH=$PP} ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_DIAG_ROOTCUTS=1 ENOMOTO_T_MIP_SEED=1 OPENBLAS_NUM_THREADS=1 timeout 900 python3 scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$p.mps --time-limit 600 --threads 1 2> >(grep -E "^ROOTCUTS|^MIP: +[0-9.]+s nodes|^MIP: restart [0-9]+ \(" | gzip > $D/${p}_$a.log.gz) | tail -1)
  echo "$p $a $r" | tee -a $D/res.txt
done; done
