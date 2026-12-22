#!/bin/bash
S=/tmp/claude-0/s/523365625606/scratchpad/rw
M=/home/user/es_coll/.miplib_cache/railway_8_1_0.mps
export OPENBLAS_NUM_THREADS=1
cd $S
for s in 4 5 6 7 8; do echo "tip s$s $(SEED=$s python3 tsrun2.py /home/user/enomoto_solver $M 1 600 $S/tip_s$s.log)"; done
for s in 3 4 5; do echo "v021 s$s $(SEED=$s PY=/home/user/es_coll/.v021env/bin/python python3 tsrun2.py /home/user/es_coll $M 1 600 $S/v021_s$s.log)"; done
for s in 2 3; do echo "c1219 s$s $(SEED=$s python3 tsrun2.py /home/user/es_coll $M 1 600 $S/c1219_s$s.log)"; done
