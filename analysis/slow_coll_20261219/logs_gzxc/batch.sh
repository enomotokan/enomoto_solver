#!/bin/bash
# Gzxc: bienst2・neos-4760493-puerua を HiGHS 1T と先端 1T (種 1、600 秒) で解く。1 つずつ順に。
D=$(dirname "$(readlink -f "$0")"); R=/home/user/enomoto_solver; WT=/home/user/es_tip
M=$R/.git/measuring; printf "pid $$\nslow_coll Gzxc batch.sh\n" > $M; trap "rm -f $M" EXIT
for p in ${PROBS:-bienst2 neos-4760493-puerua}; do
  [ -s $D/$p.highs1.txt ] || OPENBLAS_NUM_THREADS=1 python3 $D/../logs_hsfast/hrun.py $R/.miplib_cache/$p.mps $D/$p.highs1.log > $D/$p.highs1.txt 2>&1
  [ -s $D/$p.tip1.json ] || python3 $D/../tsrun2.py $WT $R/.miplib_cache/$p.mps 1 600 $D/$p.tip1.err > $D/$p.tip1.json
done
echo all-done
