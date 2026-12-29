#!/bin/bash
# waihi 4T 種 3 (kql3h) の足踏みに、範囲の確かめ =7 が効くか: bash rc7.sh <版 (7b56fd1ff3 + ../proto1.patch)> [回数 3]。=1 と =7 を交互に直列で。制限 900 秒の求解を 540 秒で止める (根のループが見えればよい)
# repro.sh から、その場での解き直し (CUT_LP_RESOLVE) と書き出しを外し、LP 1 本ごとの記録 (LPLONG・LPFLIP・LPRANGE) を足した形
V=$1; cd "$(dirname "$0")"; mkdir -p logs; ME=$(git rev-parse --absolute-git-dir)/measuring; [ -e $ME ] && exit 1; printf "pid %s\nwhat waihi rc7\n" $$ > $ME; trap 'rm -f $ME' EXIT
for k in $(seq ${2:-3}); do for c in 1 7; do o=logs/rc${c}_$k.log; [ -s $o.gz ] && continue
  PYTHONPATH=$V/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_THREADS=4 ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=3 ENOMOTO_T_MIP_LCGTCLK_LATE=1 ENOMOTO_MIP_OBJUB=kql3h ENOMOTO_MIP_LCGMEM=1 ENOMOTO_MIP_DIAG_CUTPROG=1 ENOMOTO_DIAG_LPLONG=1 ENOMOTO_T_DUAL_RANGE_CHECK=$c \
    timeout -s KILL 540 python3 -u ../../sumfold_20261225/bounds.py --one ../../../.miplib_cache/neos-4532248-waihi.mps 900 0 > $o 2>&1; gzip -f $o; done; done
