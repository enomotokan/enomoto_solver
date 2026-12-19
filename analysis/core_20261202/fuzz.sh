#!/bin/bash
# 段 2 (ENOMOTO_MIP_LBBOARD) の誤答の確かめ: release019 の fuzz の組を、口あり (+ 口に書く役 OBJSHAVE、4 スレッド) で回す。
# リポジトリの根から: bash analysis/core_20261202/fuzz.sh → analysis/core_20261202/fuzz/*.txt (末尾 5 行)。ログ本体はコミットしない。
set -u
cd "$(dirname "$0")/../.."
L=analysis/core_20261202/fuzz; mkdir -p $L/logs
E0="ENOMOTO_MIP_LBBOARD=1 ENOMOTO_MIP_OBJSHAVE=1 ENOMOTO_MIP_THREADS=4"
run() { name=$1; shift; echo "== $name: $*"; env $E0 "$@" > $L/logs/$name.log 2>&1; echo "rc=$?" > $L/$name.txt; tail -5 $L/logs/$name.log >> $L/$name.txt; cat $L/$name.txt; }
run fuzz_tiny ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
run fuzz_highs ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
run fuzz_objint python3 analysis/objint_20261112/fuzz_objint.py 1000 0
run fuzz_slack python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
echo all-done
