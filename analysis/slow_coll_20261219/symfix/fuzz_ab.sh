#!/bin/bash
# neos-1324574 の直し A+B (ENOMOTO_MIP_DEPDROP=sa・ENOMOTO_MIP_SYM_OF_ORBIT_AUTO=1) で fuzz 一式を本当のスレッド数で回す (analysis/finalcheck_20261209/fuzz_default.sh の写しに、対称性の fuzz (sym_infeas) を足したもの)。
# リポジトリの根から: bash analysis/slow_coll_20261219/symfix/fuzz_ab.sh <スレッド数>
# 環境変数 ENOMOTO_* は全部外してから A+B の 2 つだけを入れる。ログは analysis/slow_coll_20261219/symfix/fuzz_logs/t<スレッド数>/ (コミットしない)。
# 各本の始めに thrcheck.py で 2 問だけ回し、Model.solve に渡ったスレッド数を印字する (THREADS-SEEN {スレッド数: 回数})。
set -u
cd "$(dirname "$0")/../../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_THREADS=${1:?スレッド数}
export ENOMOTO_MIP_DEPDROP=sa ENOMOTO_MIP_SYM_OF_ORBIT_AUTO=1
L=analysis/slow_coll_20261219/symfix/fuzz_logs/t$ENOMOTO_MIP_THREADS; mkdir -p $L
G="env ENOMOTO_MIP_REL_GAP=1e-9"
# run 名前 台本 問題数 [残りの引数...]
run() {
  name=$1; sc=$2; n=$3; shift 3
  # 続きから: 出力 ($OUT) に結果まで出た本は飛ばす (コンテナの再起動に備える)
  if [ -n "${OUT:-}" ] && awk -v n="== $name " 'index($0,n)==1{f=1;next} f&&/^(bad|done) /{print "x";exit} /^== /{f=0}' "$OUT" | grep -q x; then return; fi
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
run fuzz_sym_infeas scripts/mip_fuzz_sym_infeas.py 200 0
