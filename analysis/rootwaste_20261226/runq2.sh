#!/bin/bash
# VBCLQ_E_ONCE の check_default・fuzz 1T/4T と、重い 7 問の TKSCAN=2 (段ごとの CPU 秒 ÷ 手間、../ticksec_20261225/run_ts.py) を直列に回す
cd "$(dirname "$0")/../.."
M=$PWD; D=analysis/rootwaste_20261226
echo "pid $$
what FKBv rootwaste runq2
start $(date '+%Y-%m-%d %H:%M:%S')" > .git/measuring
OPENBLAS_NUM_THREADS=1 python3 analysis/protoscreen_20261124/check_default.py > $D/check_default_e.txt 2>&1
FZTAG=e bash $D/fuzz.sh 1 > $D/fuzz_e_t1.out 2>&1
FZTAG=e bash $D/fuzz.sh 4 > $D/fuzz_e_t4.out 2>&1
pkill -f "run_miplib_benchmark.py --worker"
OPENBLAS_NUM_THREADS=1 python3 analysis/ticksec_20261225/run_ts.py $M $D/heavy7.json 300 $D/ts_heavy7.jsonl 1 $(ls /usr/lib/linux-tools*/perf | tail -1)
rm -f .git/measuring
