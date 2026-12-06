#!/bin/bash
# MEMGUARD_PRE=mk を既定にした版 (2026-12-06) で、release019 と同じ fuzz 7 本 (analysis/regress_20261205/fuzz_default_1206.sh と同じ組) を回す。
# リポジトリの根から: bash analysis/memest_20261205/fuzz_default_mk.sh <スレッド数> [lim]
# 2 つめに lim を渡すと ENOMOTO_T_MIP_MEMGUARD_LIMIT=300000000 (3 億バイト) で、写しを持てない道を通す。
# ログは analysis/memest_20261205/fuzz_logs/default_t*/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_THREADS=${1:-1}
S=""
if [ "${2:-}" = lim ]; then export ENOMOTO_T_MIP_MEMGUARD_LIMIT=300000000; S=lim; fi
L=analysis/memest_20261205/fuzz_logs/default_t$ENOMOTO_MIP_THREADS$S; mkdir -p $L
run() { name=$1; shift; echo "== $name (t$ENOMOTO_MIP_THREADS$S): $*"; "$@" > $L/$name.log 2>&1; echo "rc=$?"; tail -3 $L/$name.log; }
run fuzz_tiny env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
run fuzz_highs env ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
run fuzz_objint python3 analysis/objint_20261112/fuzz_objint.py 1000 0
run fuzz_slack python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
run fuzz_tiny2 env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 1000
run fuzz_objint2 python3 analysis/objint_20261112/fuzz_objint.py 1000 5000
run fuzz_slack2 python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 5000
