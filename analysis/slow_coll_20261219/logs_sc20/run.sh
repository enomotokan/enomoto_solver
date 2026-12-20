#!/bin/bash
S=/tmp/claude-0/s/523365625606/scratchpad/hs
C=/home/user/es_coll/.miplib_cache
export OPENBLAS_NUM_THREADS=1
cd $S
for p in neos-4393408-tinui supportcase20; do
  echo "tip $p t1 $(SEED=1 python3 ../rw/tsrun2.py /home/user/enomoto_solver $C/$p.mps 1 600 $S/tip_${p}_t1.log)"
  echo "highs $p t1 $(python3 hrun.py $C/$p.mps 1 600 $S/highs_${p}_t1.log)"
done
echo "tip supportcase20 t4 $(SEED=1 python3 ../rw/tsrun2.py /home/user/enomoto_solver $C/supportcase20.mps 4 600 $S/tip_supportcase20_t4.log)"
echo "highs supportcase20 t4 $(python3 hrun.py $C/supportcase20.mps 4 600 $S/highs_supportcase20_t4.log)"
