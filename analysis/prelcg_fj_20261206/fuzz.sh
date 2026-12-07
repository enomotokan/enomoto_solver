#!/bin/bash
# PRELCG + PRECHAIN L (ENOMOTO_MIP_PRELCG=1 ENOMOTO_MIP_PRECHAIN=ebiL) で、スレッド数 $1 (既定 1) の fuzz (release019 と同じ組)。
# リポジトリの根から: bash analysis/prelcg_fj_20261206/fuzz.sh [スレッド数]
# ログは analysis/prelcg_fj_20261206/fuzz_t*/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
export ENOMOTO_MIP_THREADS=${1:-1} ENOMOTO_MIP_PRELCG=1 ENOMOTO_MIP_PRECHAIN=ebiL
L=analysis/prelcg_fj_20261206/fuzz_t$ENOMOTO_MIP_THREADS; mkdir -p $L
# メモリの上限 8GB (PRELCG だけで止まらなくなる fuzz_slack の種 5778 (1 スレッド) で機械ごと OOM にしないため)
run() { name=$1; shift; echo "== $name: $*"; (ulimit -v 8000000; "$@" > $L/$name.log 2>&1); echo "rc=$?"; tail -3 $L/$name.log; }
run fuzz_tiny env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
run fuzz_highs env ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
run fuzz_objint python3 analysis/objint_20261112/fuzz_objint.py 1000 0
run fuzz_slack python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
run fuzz_tiny2 env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 1000
run fuzz_objint2 python3 analysis/objint_20261112/fuzz_objint.py 1000 5000
run fuzz_slack2 python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 5000
