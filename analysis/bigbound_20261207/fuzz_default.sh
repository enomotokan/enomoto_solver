#!/bin/bash
# ENOMOTO_MIP_HUGEACT を既定にした版で、release019 と同じ fuzz 7 本 (analysis/regress_20261205/fuzz_default_1206.sh と同じ組) を回す。
# リポジトリの根から: bash analysis/bigbound_20261207/fuzz_default.sh <スレッド数>
# ログは analysis/bigbound_20261207/fuzz_logs/default_t*/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_THREADS=${1:-1}
L=analysis/bigbound_20261207/fuzz_logs/default_t$ENOMOTO_MIP_THREADS; mkdir -p $L
run() { name=$1; shift; echo "== $name (t$ENOMOTO_MIP_THREADS): $*"; "$@" > $L/$name.log 2>&1; echo "rc=$?"; tail -3 $L/$name.log; }
run fuzz_tiny env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
run fuzz_highs env ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
run fuzz_objint python3 analysis/objint_20261112/fuzz_objint.py 1000 0
run fuzz_slack python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
run fuzz_tiny2 env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 1000
run fuzz_objint2 python3 analysis/objint_20261112/fuzz_objint.py 1000 5000
run fuzz_slack2 python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 5000
run fuzz_bigbound env ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_bigbound.py 1000 0
run fuzz_rcbig env ENOMOTO_MIP_REL_GAP=1e-9 python3 analysis/prelcg_20261206/fuzz_rcbig.py 1000 0 big
