#!/bin/bash
# 試作 ENOMOTO_MIP_DOMROWMAP=1 を入れて (dynparam_20261223/prrfuzz.sh の写し)、fuzz 一式を本当のスレッド数で回す
# bash domfuzz.sh <スレッド数> [並べる数]。DRM=0 で切。どの本も時間を比べないので並べて回す。対称な問題の fuzz (symmetric・sym_infeas・binpack) を増やしてある
# 環境変数 ENOMOTO_* は全部外してから回す (既定の道筋)。ログは domcutfix_20261223/logs_fuzz/t<スレッド数>/ (コミットしない)。
# 各本の始めに thrcheck.py で 2 問だけ回し、Model.solve に渡ったスレッド数を印字する (THREADS-SEEN {スレッド数: 回数})。
set -u
cd "${ROOT:-/home/user/es_dom}"; export PYTHONPATH="$PWD/python"
for k in $(env | grep -v "^EXTRA=" | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_THREADS=${1:?スレッド数}
# DRM=def (既定化の後): DOMROWMAP は渡さず検査だけ入れる
case "${DRM:-1}" in 1) export ENOMOTO_MIP_DOMROWMAP=1 ENOMOTO_MIP_DOMROWMAP_CHECK=1;; def) export ENOMOTO_MIP_DOMROWMAP_CHECK=1;; *) export ENOMOTO_MIP_DOMROWMAP=0;; esac
# EXTRA="ENOMOTO_X=1 ..." で試作の環境変数を足す (ほかの試作の fuzz に使う)
for kv in ${EXTRA:-}; do export "$kv"; done
# 行の番号の照合 (rowidxchk、8 節)。RIC=0 で切。破れたら終了コード 98。ログを出さなくても 1 行ずつ出る
[ "${RIC:-1}" = 1 ] && export ENOMOTO_MIP_ROWIDX_CHECK=1
L=/home/user/enomoto_solver/analysis/domcutfix_20261223/logs_fuzz/${TAG:-}t$ENOMOTO_MIP_THREADS; mkdir -p $L
G="env ENOMOTO_MIP_REL_GAP=1e-9"
NP=${2:-1}
# run 名前 台本 問題数 [残りの引数...]
run() {
  while [ "$(jobs -rp | wc -l)" -ge "$NP" ]; do wait -n; done
  run1 "$@" &
}
run1() {
  name=$1; sc=$2; n=$3; shift 3
  thr=$($G python3 analysis/fuzzthreads_20261207/thrcheck.py $sc 2 "$@" 2>&1 >/dev/null | grep THREADS-SEEN)
  $G python3 $sc $n "$@" > $L/$name.log 2>&1; rc=$?
  echo "rowidx: drops $(grep -c 'ROWIDX CHECK: D' $L/$name.log), with nets at solve $(grep -c 'ROWIDX CHECK: solve' $L/$name.log), violated $(grep -c 'ROWIDX CHECK: VIOLATED' $L/$name.log)"; echo "check: $(grep -c 'DOMROWMAP CHECK: [0-9]' $L/$name.log) solutions, violated $(grep -c 'CHECK: VIOLATED' $L/$name.log)"; echo "== $name (t$ENOMOTO_MIP_THREADS): $sc $n $* | $thr | rc=$rc | $(grep -E "^bad|bad" $L/$name.log | tail -1)"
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
run fuzz_symmetric2 scripts/mip_fuzz_symmetric.py 400 5000
run fuzz_sym_infeas scripts/mip_fuzz_sym_infeas.py 500 0
run fuzz_binpack scripts/mip_fuzz_binpack.py 300 0
# 従属な等式と対称性の両方 (行が 2 とおりに外れる)。大きい問題は時間の上限つき
run fuzz_symeq1 scripts/mip_fuzz_symeq.py 600 0
FUZZ_TL=20 run fuzz_symeq2 scripts/mip_fuzz_symeq.py 200 0 2
FUZZ_TL=20 FUZZ_ROWCOST=3 run fuzz_rowcost2 scripts/mip_fuzz_symmetric.py 200 0 2
wait
