#!/bin/bash
# polishroot_20261224/fuzz_def.sh に、FUZZ_ENV="札=値 ..." で環境変数を足せるようにしたもの: FUZZ_ENV="..." bash fuzz_env.sh <スレッド数> <ログの置き場> [回す名前だけ]
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"; export PYTHONPATH="$PWD/python"
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_THREADS=${1:?スレッド数}
export OPENBLAS_NUM_THREADS=1
for kv in ${FUZZ_ENV:-}; do export "$kv"; done
L=${2:?ログの置き場}/t$ENOMOTO_MIP_THREADS; mkdir -p $L
ONLY=${3:-}
G="env ENOMOTO_MIP_REL_GAP=1e-9"
# run 名前 台本 問題数 [残りの引数...]
run() {
  name=$1; sc=$2; n=$3; shift 3; [ -n "$ONLY" ] && [ "$ONLY" != "$name" ] && return
  echo "== $name (t$ENOMOTO_MIP_THREADS): $sc $n $*"
  $G python3 analysis/fuzzthreads_20261207/thrcheck.py $sc 2 "$@" 2>&1 >/dev/null | grep THREADS-SEEN
  $G python3 $sc $n "$@" > $L/$name.log 2>&1; echo "rc=$?"; tail -1 $L/$name.log
}
# release019 の 7 本 (どの台本も mip_rel_gap=1e-9 を Model.solve に渡すので、外の ENOMOTO_MIP_REL_GAP=1e-9 と同じ)
run fuzz_tiny benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
run fuzz_highs scripts/mip_fuzz_vs_highs.py 300 0
run fuzz_objint analysis/objint_20261112/fuzz_objint.py 1000 0
run fuzz_slack analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
run fuzz_tiny2 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 1000
run fuzz_objint2 analysis/objint_20261112/fuzz_objint.py 1000 5000
run fuzz_slack2 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 5000
# 巨大な有限の境界 (analysis/bigbound_20261207)
run fuzz_bigbound scripts/mip_fuzz_bigbound.py 1000 0
run fuzz_rcbig analysis/prelcg_20261206/fuzz_rcbig.py 1000 0 big
# ほかの scripts/mip_fuzz_*.py
run fuzz_clique scripts/mip_fuzz_clique.py 500 0
run fuzz_fixed_charge scripts/mip_fuzz_fixed_charge.py 500 0
run fuzz_genlazy scripts/mip_fuzz_genlazy.py 500 0
run fuzz_symmetric scripts/mip_fuzz_symmetric.py 200 0
run fuzz_components scripts/mip_fuzz_components.py 200 0
run fuzz_mcf scripts/mip_fuzz_mcf.py 200 0
