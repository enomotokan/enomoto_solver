#!/bin/bash
# bab6 1T の根の LP の解き方の比べ (rlp.py) と、VBCLQ_E_ONCE の前後比べ (run.py jobs_e.json) を直列に回す
cd "$(dirname "$0")"
M=/home/user/enomoto_solver; T="ENOMOTO_LU_TINY_HS=1i ENOMOTO_LU_BTRAN_TINY=1"
echo "pid $$
what FKBv rootwaste runq
start $(date '+%Y-%m-%d %H:%M:%S')" > $M/.git/measuring
r() { pkill -f "run_miplib_benchmark.py --worker"; timeout 900 python3 rlp.py $M bab6 600 "$@" ENOMOTO_DEBUG_RACE=1; }
r def
r scale0 ENOMOTO_MIP_G5SEQ_SCALE=0
r scalef ENOMOTO_MIP_G5SEQ_SCALE=f
r g5off ENOMOTO_MIP_G5SEQ=0
r def_tiny $T
r scalef_tiny ENOMOTO_MIP_G5SEQ_SCALE=f $T
r g5off_tiny ENOMOTO_MIP_G5SEQ=0 $T
rm -f $M/.git/measuring
pkill -f "run_miplib_benchmark.py --worker"; timeout 4000 python3 run.py jobs_e.json res_e.jsonl $M
