#!/bin/bash
# 240 問の 1T 120 秒 (既定・種 1) で、LP 1 本の手間が「基底なしの根の LP の手間 (行数の比で縮める)」を超えた LP を数える: bash cnt.sh <診断版>  (3 本並列)
export W=$1; cd "$(dirname "$0")"; mkdir -p logs/cnt; ME=$(git rev-parse --git-dir)/measuring; printf "pid %s\nwhat lpstall cnt\n" $$ > $ME
one() { p=$1; o=logs/cnt/$p.log; [ -s $o.gz ] && return; env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_DIAG_LPLONG=1 ENOMOTO_MIP_LPSCALE_LOG=2 ENOMOTO_T_MIP_SEED=1 timeout 300 python3 $W/scripts/run_miplib_benchmark.py --worker-ours ../../.miplib_cache/$p.mps --time-limit 120 --threads 1 2>&1 | grep -E "LPLONG|LPRETRY|LPFLIP|LPRANGE|RANGECHK:|LPSCALE: (heavy|twin Error)|cut round [0-9]+: [0-9]+ cuts|cut loop done|root LP [-0-9]|PRICEDROP|^\{" > $o; gzip -f $o; }; export -f one
python3 -c "
import json,random
P=json.load(open('../rel240g_20261228/problems.json'))['all'];random.Random('lpstall').shuffle(P);print(*P,sep='\n')" | xargs -P 3 -I{} bash -c 'one {}'; rm -f $ME; echo done > cnt.done
