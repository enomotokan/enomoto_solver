#!/bin/bash
S=/tmp/claude-0/s/523365625606/scratchpad/hs
M=/home/user/es_coll/.miplib_cache/supportcase20.mps
export OPENBLAS_NUM_THREADS=1
cd $S
for v in "csgap ENOMOTO_MIP_CUTSTALL_GAP=1e-3" "sthighs ENOMOTO_MIP_CUT_STALL_HIGHS=1"; do set -- $v; n=$1; shift
echo "$n $(SEED=1 python3 ../rw/tsrun2.py /home/user/enomoto_solver $M 1 600 $S/kn/$n.log "$@")"; done
