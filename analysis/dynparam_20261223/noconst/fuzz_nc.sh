#!/bin/bash
# ENOMOTO_MIP_NOCONST=b1,b2 の fuzz 一式 (../prrfuzz.sh の写しに、ほかの scripts/*fuzz*.py を足したもの)。bash fuzz_nc.sh <スレッド数>
# NC=… で印を替える (NC= と空で渡すと環境変数を付けず今の既定、NC=0 で前の形)。
set -u
cd "${ROOT:-/home/user/es_nc}"; export PYTHONPATH="$PWD/python"
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_THREADS=${1:?スレッド数}
[ -n "${NC-b1,b2}" ] && export ENOMOTO_MIP_NOCONST="${NC-b1,b2}"
L=/home/user/enomoto_solver/analysis/dynparam_20261223/noconst/logs_fuzz/${TAG:-b12}_t$ENOMOTO_MIP_THREADS; mkdir -p $L
G="env ENOMOTO_MIP_REL_GAP=1e-9"
# run 名前 台本 問題数 [残りの引数...]
run() {
  name=$1; sc=$2; n=$3; shift 3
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

run fuzz_bigm scripts/mip_fuzz_bigm.py 200 0
run fuzz_binpack scripts/mip_fuzz_binpack.py 100 0
run fuzz_implint scripts/mip_fuzz_implint.py 300 0
run fuzz_objclq scripts/mip_fuzz_objclq.py 200 0
run fuzz_sym_infeas scripts/mip_fuzz_sym_infeas.py 100 0
run fuzz_symeq scripts/mip_fuzz_symeq.py 200 0
run fuzz_wide scripts/lp_fuzz_wide.py 1000 0
run fuzz_wide_mip scripts/lp_fuzz_wide.py 500 0 mip
run fuzz_lp scripts/lp_fuzz_vs_highs.py 500
