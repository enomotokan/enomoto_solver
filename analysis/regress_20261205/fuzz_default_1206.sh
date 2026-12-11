#!/bin/bash
# GAP1_FFADAPT=e と VBCLQ=e を既定にした版 (2026-12-06) で、スレッド数 $1 (既定 1) で、release019 の fuzz と同じ組を回す。
# リポジトリの根から: bash analysis/regress_20261205/fuzz_default_1206.sh [スレッド数]
# ログは analysis/regress_20261205/fuzz_default_1206_t*/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
export ENOMOTO_MIP_THREADS=${1:-1}

L=analysis/regress_20261205/fuzz_default_1206_t$ENOMOTO_MIP_THREADS; mkdir -p $L
run() { name=$1; shift; echo "== $name: $*"; "$@" > $L/$name.log 2>&1; echo "rc=$?"; tail -3 $L/$name.log; }
run fuzz_tiny env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
run fuzz_highs env ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
run fuzz_objint python3 analysis/objint_20261112/fuzz_objint.py 1000 0
run fuzz_slack python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
run fuzz_tiny2 env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 1000
run fuzz_objint2 python3 analysis/objint_20261112/fuzz_objint.py 1000 5000
run fuzz_slack2 python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 5000
