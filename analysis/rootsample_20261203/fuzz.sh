#!/bin/bash
# ROOTSAMPLE の誤答の確かめ: release019 の fuzz 7 本を `ENOMOTO_MIP_ROOTSAMPLE=1 ENOMOTO_MIP_THREADS=4` で回す。
# リポジトリの根から: bash analysis/rootsample_20261203/fuzz.sh → analysis/rootsample_20261203/fuzz/*.txt (ログ本体はコミットしない)
set -u
cd "$(dirname "$0")/../.."
L=analysis/rootsample_20261203/fuzz; mkdir -p $L/logs
E0="ENOMOTO_MIP_ROOTSAMPLE=1 ENOMOTO_MIP_THREADS=4"
run() { name=$1; shift; env $E0 "$@" > $L/logs/$name.log 2>&1; echo "rc=$?" > $L/$name.txt; tail -3 $L/logs/$name.log >> $L/$name.txt; echo "== $name"; cat $L/$name.txt; }
run fuzz_tiny ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
run fuzz_highs ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
run fuzz_objint python3 analysis/objint_20261112/fuzz_objint.py 1000 0
run fuzz_slack python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
run fuzz_tiny2 ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 1000
run fuzz_objint2 python3 analysis/objint_20261112/fuzz_objint.py 1000 5000
run fuzz_slack2 python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 5000
echo all-done
