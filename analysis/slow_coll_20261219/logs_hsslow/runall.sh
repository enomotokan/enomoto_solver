#!/bin/bash
# 1T・種 1・600 秒で、先端 (作業木 /home/user/es_slow) と HiGHS 1.16.1 を 1 本ずつ順に回す
D=/home/user/enomoto_solver/analysis/slow_coll_20261219/logs_hsslow
T=/home/user/enomoto_solver/analysis/slow_coll_20261219/tsrun2.py
C=/home/user/enomoto_solver/.miplib_cache
for p in neos-1396125 k16x240b; do
  [ -s $D/$p.highs.log ] || echo "$p highs $(OPENBLAS_NUM_THREADS=1 python3 $D/hrun.py $C/$p.mps $D/$p.highs.log)" >> $D/results.txt
  [ -s $D/$p.tip.err ] || echo "$p tip $(python3 $T /home/user/es_slow $C/$p.mps 1 600 $D/$p.tip.err)" >> $D/results.txt
done
