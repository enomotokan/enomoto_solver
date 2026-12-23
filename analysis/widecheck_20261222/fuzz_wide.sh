#!/bin/bash
# widecheck (2026-12-22、HEAD5 の依頼): fuzzthreads_20261207/fuzz_default.sh の写しで、本数を 5 倍、種を 30000 番台・40000 番台にずらしたもの。
# 元: 既定の道筋の fuzz 一式を、本当のスレッド数で回す (台本が ENOMOTO_MIP_THREADS を threads として Model.solve に渡すように直した後)。
# リポジトリの根から: bash analysis/widecheck_20261222/fuzz_wide.sh <スレッド数>
# 環境変数 ENOMOTO_* は全部外してから回す (既定の道筋)。ログは analysis/fuzzthreads_20261207/fuzz_logs/t<スレッド数>/ (コミットしない)。
# 各本の始めに thrcheck.py で 2 問だけ回し、Model.solve に渡ったスレッド数を印字する (THREADS-SEEN {スレッド数: 回数})。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_THREADS=${1:?スレッド数}
L=analysis/widecheck_20261222/fuzz_logs/t$ENOMOTO_MIP_THREADS; mkdir -p $L
G="env ENOMOTO_MIP_REL_GAP=1e-9"
# run 名前 台本 問題数 [残りの引数...]
run() {
  name=$1; sc=$2; n=$3; shift 3
  echo "== $name (t$ENOMOTO_MIP_THREADS): $sc $n $*"
  $G python3 analysis/fuzzthreads_20261207/thrcheck.py $sc 2 "$@" 2>&1 >/dev/null | grep THREADS-SEEN
  $G python3 $sc $n "$@" > $L/$name.log 2>&1; echo "rc=$?"; tail -1 $L/$name.log
}
# release019 の 7 本 (どの台本も mip_rel_gap=1e-9 を Model.solve に渡すので、外の ENOMOTO_MIP_REL_GAP=1e-9 と同じ)
run fuzz_tiny benchmarks/equiv2_bug_20261022/fuzz_tiny.py 2000 30000
run fuzz_highs scripts/mip_fuzz_vs_highs.py 1500 30000
run fuzz_objint analysis/objint_20261112/fuzz_objint.py 5000 30000
run fuzz_slack analysis/wrongans_20261112/seed14/fuzz_slack.py 5000 30000
run fuzz_tiny2 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 2000 41000
run fuzz_objint2 analysis/objint_20261112/fuzz_objint.py 5000 45000
run fuzz_slack2 analysis/wrongans_20261112/seed14/fuzz_slack.py 5000 45000
# 巨大な有限の境界 (analysis/bigbound_20261207)
run fuzz_bigbound scripts/mip_fuzz_bigbound.py 5000 30000
run fuzz_rcbig analysis/prelcg_20261206/fuzz_rcbig.py 5000 30000 big
# ほかの scripts/mip_fuzz_*.py
run fuzz_clique scripts/mip_fuzz_clique.py 2500 30000
run fuzz_fixed_charge scripts/mip_fuzz_fixed_charge.py 2500 30000
run fuzz_genlazy scripts/mip_fuzz_genlazy.py 2500 30000
run fuzz_symmetric scripts/mip_fuzz_symmetric.py 1000 30000
run fuzz_components scripts/mip_fuzz_components.py 1000 30000
run fuzz_mcf scripts/mip_fuzz_mcf.py 1000 30000
