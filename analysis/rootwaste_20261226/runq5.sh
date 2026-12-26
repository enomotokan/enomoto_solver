#!/bin/bash
# G5SEQ_SAME が働く問題で、1T の根の LP を既定と札ありで解く (rlp.py、上限 600 秒)
cd "$(dirname "$0")"; M=/home/user/enomoto_solver
for p in $(python3 -c "import json; print(' '.join(json.load(open('same_work.json'))))"); do
  pkill -f "run_miplib_benchmark.py --worker"; timeout 700 python3 rlp.py $M $p 600 w_def ENOMOTO_DEBUG_RACE=1 > /dev/null
  pkill -f "run_miplib_benchmark.py --worker"; timeout 700 python3 rlp.py $M $p 600 w_same ENOMOTO_DEBUG_RACE=1 ENOMOTO_MIP_G5SEQ_SAME=1 > /dev/null
done
