#!/bin/bash
# 試作 ENOMOTO_MIP_SCCEQ (強連結成分による同値の代入) を付けて、スレッド数 $1 (既定 1) で、いつもの fuzz 7 本と対称性の fuzz 2 本を回す。
# リポジトリの根から: ENOMOTO_MIP_SCCEQ=1 [ENOMOTO_MIP_PRELCG=A] bash analysis/scceq_20261207/fuzz.sh [スレッド数]
# ログは analysis/scceq_20261207/fuzz_<SCCEQ の値>_<PRELCG の値>_t*/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
export ENOMOTO_MIP_THREADS=${1:-1}

L=analysis/scceq_20261207/fuzz_${ENOMOTO_MIP_SCCEQ:-def}_${ENOMOTO_MIP_PRELCG:-def}_t$ENOMOTO_MIP_THREADS; mkdir -p $L
run() { name=$1; shift; echo "== $name: $*"; "$@" > $L/$name.log 2>&1; echo "rc=$?"; tail -3 $L/$name.log; }
run fuzz_sym python3 scripts/mip_fuzz_symmetric.py 300 0
run fuzz_sym2 python3 scripts/mip_fuzz_symmetric.py 200 1000 2
run fuzz_tiny env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
run fuzz_highs env ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
run fuzz_objint python3 analysis/objint_20261112/fuzz_objint.py 1000 0
run fuzz_slack python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
run fuzz_tiny2 env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 1000
run fuzz_objint2 python3 analysis/objint_20261112/fuzz_objint.py 1000 5000
run fuzz_slack2 python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 5000
