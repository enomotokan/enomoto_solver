#!/bin/bash
# (analysis/finclean_20261209/fuzz.sh の写し) CMIRABS の直しの確かめ: 既定の道の fuzz 一式に EQLIT・PRELCG=AN を足し、本当のスレッド数で回す。
# リポジトリの根から: bash analysis/cmirabs_20261209/fuzz.sh <スレッド数> [CMIRABS の値 (既定は未設定 = 入)]
# ENOMOTO_* は全部外してから回す。ログは analysis/cmirabs_20261209/fuzz_logs/t<スレッド数>/ (コミットしない)。
# 各本の始めに thrcheck.py で 2 問だけ回し、Model.solve に渡ったスレッド数を印字する (THREADS-SEEN {スレッド数: 回数})。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_THREADS=${1:?スレッド数}
[ -n "${2:-}" ] && export ENOMOTO_MIP_CMIRABS=$2
L=analysis/cmirabs_20261209/fuzz_logs/t$ENOMOTO_MIP_THREADS; mkdir -p $L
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
run fuzz_symrestart analysis/knowstore_20261208/fuzz_symrestart.py 300 0
# EQLIT (analysis/eqlit_20261209) と、誤答の出た PRELCG=AN の道
ENOMOTO_MIP_EQLIT=1 run fuzz_eqlit analysis/eqlit_20261209/fuzz_eqlit.py 300 0
ENOMOTO_MIP_PRELCG=AN run fuzz_bigbound_AN scripts/mip_fuzz_bigbound.py 1000 0
ENOMOTO_MIP_PRELCG=AN run fuzz_highs_AN scripts/mip_fuzz_vs_highs.py 300 0
