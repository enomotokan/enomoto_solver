#!/bin/bash
S=/tmp/claude-0/s/523365625606/scratchpad/hs
C=/home/user/es_coll/.miplib_cache
export OPENBLAS_NUM_THREADS=1
cd $S
for v in "tr0 ENOMOTO_MIP_TREE_RESTART=0" "tr0csgap ENOMOTO_MIP_TREE_RESTART=0 ENOMOTO_MIP_CUTSTALL_GAP=1e-3"; do set -- $v; n=$1; shift
echo "sc20 $n $(SEED=1 python3 ../rw/tsrun2.py /home/user/enomoto_solver $C/supportcase20.mps 1 600 $S/kn/$n.log "$@")"; done
for s in 2 3; do echo "tinui s$s $(SEED=$s python3 ../rw/tsrun2.py /home/user/enomoto_solver $C/neos-4393408-tinui.mps 1 600 $S/kn/tinui_s$s.log)"; done
