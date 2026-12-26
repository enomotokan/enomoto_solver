#!/bin/bash
# SB_FRESH_LU の確かめと広さ: P58 1T 60 秒 (入・切)、根の重い 10 問 1T 300 秒 (入・切)、check_default、fuzz 1T/4T を直列に
cd "$(dirname "$0")"; M=/home/user/enomoto_solver
pkill -f "run_miplib_benchmark.py --worker"; timeout 7000 python3 run.py jobs_sfp58.json res_sfp58.jsonl $M
pkill -f "run_miplib_benchmark.py --worker"; timeout 7000 python3 run.py jobs_sfh10.json res_sfh10.jsonl $M
cd $M; echo "pid $$
what FKBv sbfresh check
start $(date '+%F %T')" > .git/measuring
OPENBLAS_NUM_THREADS=1 python3 analysis/protoscreen_20261124/check_default.py > analysis/rootwaste_20261226/check_default_sf.txt 2>&1
FZTAG=sf bash analysis/rootwaste_20261226/fuzz.sh 1 > analysis/rootwaste_20261226/fuzz_sf_t1.out 2>&1
FZTAG=sf bash analysis/rootwaste_20261226/fuzz.sh 4 > analysis/rootwaste_20261226/fuzz_sf_t4.out 2>&1
rm -f .git/measuring
