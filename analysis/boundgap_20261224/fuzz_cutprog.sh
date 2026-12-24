#!/bin/bash
# fuzz 一式 (analysis/rr2_20261223/fuzz_env.sh と同じ 15 本) を、時間の制限 600 秒と、すぐ上限に着くカットの割合で回す (CUTPROG の延長を毎回通すため)。
# リポジトリの根から: PYTHONPATH=<作業木>/python bash analysis/boundgap_20261224/fuzz_cutprog.sh <スレッド数> <ログの置き場> [ENOMOTO_…=値 ...]
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_THREADS=${1:?スレッド数}; L=${2:?置き場}; shift 2; mkdir -p $L
export ENOMOTO_T_MIP_CUT_TIME_FRAC=1e-9 ENOMOTO_MIP_REL_GAP=1e-9 OPENBLAS_NUM_THREADS=1
for kv in "$@"; do export "$kv"; done
python3 -c "import enomoto_solver; print('module', enomoto_solver.__file__)"
run() { name=$1; shift; echo "== $name (t$ENOMOTO_MIP_THREADS): $*"; nice -n 19 python3 analysis/boundgap_20261224/fuzz_tl.py "$@" > $L/$name.log 2>&1; echo "rc=$? $(tail -1 $L/$name.log | cut -c1-200)"; }
run fuzz_tiny benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
run fuzz_highs scripts/mip_fuzz_vs_highs.py 300 0
run fuzz_objint analysis/objint_20261112/fuzz_objint.py 1000 0
run fuzz_slack analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
run fuzz_tiny2 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 1000
run fuzz_objint2 analysis/objint_20261112/fuzz_objint.py 1000 5000
run fuzz_slack2 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 5000
run fuzz_bigbound scripts/mip_fuzz_bigbound.py 1000 0
run fuzz_rcbig analysis/prelcg_20261206/fuzz_rcbig.py 1000 0 big
run fuzz_clique scripts/mip_fuzz_clique.py 500 0
run fuzz_fixed_charge scripts/mip_fuzz_fixed_charge.py 500 0
run fuzz_genlazy scripts/mip_fuzz_genlazy.py 500 0
run fuzz_symmetric scripts/mip_fuzz_symmetric.py 200 0
run fuzz_components scripts/mip_fuzz_components.py 200 0
run fuzz_mcf scripts/mip_fuzz_mcf.py 200 0
echo FUZZ_DONE
