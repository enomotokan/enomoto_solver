#!/bin/bash
# one.sh 問題 スレッド 名前 [環境変数...]  → 時刻付きのログ
# analysis/polishtime_20261210 で使った。ENOMOTO_MIP_LOG=1・POLISH_STATS=1 で回し、各行に始めからの秒を付ける
p=$1 t=$2 name=$3; shift 3
D=${POLLOG:-/tmp}  # ログの置き場 (コミットしない)
cd /home/user/enomoto_solver
t0=$(date +%s.%N)
env "$@" ENOMOTO_MIP_THREADS=$t ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_POLISH_STATS=1 timeout 900 python3 scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$p.mps --time-limit 600 --threads $t 2>&1 \
 | python3 -u -c '
import sys,time
t0=float(sys.argv[1])
for l in sys.stdin: sys.stdout.write("%8.3f %s"%(time.time()-t0,l))' $t0 > $D/${p}_t${t}_$name.log
tail -1 $D/${p}_t${t}_$name.log
