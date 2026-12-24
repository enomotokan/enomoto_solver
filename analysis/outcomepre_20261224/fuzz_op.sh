#!/bin/bash
# fuzzthreads_20261207/fuzz_default.sh と同じ fuzz 一式 (15 本) を、ENOMOTO_MIP_OUTCOME_PRE の切・入で、何本かずつ同時に回す (秒は比べない)。
# リポジトリの根から: bash analysis/outcomepre_20261224/fuzz_op.sh <スレッド数> <off|札> <同時の本数>
# ENOMOTO_* は全部外してから印だけ足す。ログは fuzz_logs/t<スレッド数>_<off|札>/ (コミットしない)。1 本 1 行 (終了コード、渡ったスレッド数、最後の行)。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_THREADS=${1:?スレッド数} OPENBLAS_NUM_THREADS=1
[ "${2:?off か札}" = off ] || export ENOMOTO_MIP_OUTCOME_PRE=$2
export ENOMOTO_MIP_REL_GAP=1e-9
export L=analysis/outcomepre_20261224/fuzz_logs/t$1_$2; mkdir -p $L
one() {
  name=$1; sc=$2; n=$3; shift 3
  thr=$(python3 analysis/fuzzthreads_20261207/thrcheck.py $sc 2 "$@" 2>&1 >/dev/null | grep THREADS-SEEN)
  python3 $sc $n "$@" > $L/$name.log 2>&1; rc=$?
  echo "$name rc=$rc [$thr] $(tail -1 $L/$name.log)"
}
export -f one
xargs -P "${3:?同時の本数}" -I{} bash -c 'one {}' <<'EOF'
fuzz_tiny benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
fuzz_highs scripts/mip_fuzz_vs_highs.py 300 0
fuzz_objint analysis/objint_20261112/fuzz_objint.py 1000 0
fuzz_slack analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
fuzz_tiny2 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 1000
fuzz_objint2 analysis/objint_20261112/fuzz_objint.py 1000 5000
fuzz_slack2 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 5000
fuzz_bigbound scripts/mip_fuzz_bigbound.py 1000 0
fuzz_rcbig analysis/prelcg_20261206/fuzz_rcbig.py 1000 0 big
fuzz_clique scripts/mip_fuzz_clique.py 500 0
fuzz_fixed_charge scripts/mip_fuzz_fixed_charge.py 500 0
fuzz_genlazy scripts/mip_fuzz_genlazy.py 500 0
fuzz_symmetric scripts/mip_fuzz_symmetric.py 200 0
fuzz_components scripts/mip_fuzz_components.py 200 0
fuzz_mcf scripts/mip_fuzz_mcf.py 200 0
EOF
