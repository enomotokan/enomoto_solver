#!/bin/bash
# DUALEQ_CS を既定にした版の確かめ (リポジトリの根から: bash analysis/slow_coll_20261219/dualeqcs/run_default.sh)。
# check_default (既定・=0)、nsrand-ipx の刻みのログ、fuzz 一式 (fuzz_def.sh、1T・4T)、fuzz_dualeqcs 1000 (1T・4T)。
cd "$(dirname "$0")/../../.."
D=analysis/slow_coll_20261219/dualeqcs
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export OPENBLAS_NUM_THREADS=1
grep -q 全部一致 $D/check_default_newdef.out 2>/dev/null || python3 analysis/protoscreen_20261124/check_default.py > $D/check_default_newdef.out 2>&1
grep -q 全部一致 $D/check_default_newdef_cs0.out 2>/dev/null || python3 analysis/protoscreen_20261124/check_default.py ENOMOTO_MIP_DUALEQ_CS=0 > $D/check_default_newdef_cs0.out 2>&1
ENOMOTO_MIP_LOG=1 timeout 100 python3 scripts/run_miplib_benchmark.py --worker-ours "$(python3 -c "import sys; sys.path.insert(0, 'scripts'); import run_miplib_benchmark as rb; from pathlib import Path; print(rb.fetch('nsrand-ipx', Path('.miplib_cache')))")" --time-limit 10 --threads 1 2>&1 | grep -E "DUALEQ|objective step with" > $D/nsrand_newdef_log.txt
bash $D/fuzz_def.sh > $D/fuzz_newdef.out 2>&1
for t in 1 4; do echo "== dualeqcs t$t" >> $D/fuzz_newdef.out; ENOMOTO_MIP_THREADS=$t python3 $D/fuzz_dualeqcs.py 1000 0 2>&1 | tail -3 >> $D/fuzz_newdef.out; done
echo ALLDONE
