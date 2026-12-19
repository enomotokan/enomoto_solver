#!/bin/bash
# ROOTRACE の誤答の確かめ (analysis/reg4t_20261202/fuzz_mg.sh と同じ 7 本)。pip install -e . した当方で、4 スレッド・ENOMOTO_MIP_ROOTRACE=<値> で回す。
# bash analysis/rootrace_20261204/fuzz.sh <値> (1 か c)。ログは analysis/rootrace_20261204/fuzz_logs/ (コミットしない)。
set -u
V=$1
D=$(cd "$(dirname "$0")" && pwd); L=$D/fuzz_logs; mkdir -p $L
cd "$D/../.."
export ENOMOTO_MIP_ROOTRACE=$V ENOMOTO_MIP_THREADS=4
python3 -c "import enomoto_solver as e; print(e.__file__)"
run() { name=$1; shift; echo "== $name (ROOTRACE=$V, 4T): $*"; "$@" > $L/${name}_$V.log 2>&1; echo "rc=$?"; tail -2 $L/${name}_$V.log; }
run fuzz_tiny env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
run fuzz_highs env ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
run fuzz_objint python3 analysis/objint_20261112/fuzz_objint.py 1000 0
run fuzz_slack python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
run fuzz_tiny2 env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 1000
run fuzz_objint2 python3 analysis/objint_20261112/fuzz_objint.py 1000 5000
run fuzz_slack2 python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 5000
