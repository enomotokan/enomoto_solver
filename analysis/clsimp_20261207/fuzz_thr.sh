#!/bin/bash
# CLSIMP の確かめ: analysis/fuzzthreads_20261207/fuzz_default.sh を写し、試作の環境変数を足した。fuzz 一式を、本当のスレッド数で回す (台本が ENOMOTO_MIP_THREADS を threads として Model.solve に渡すように直した後)。
# リポジトリの根から: bash analysis/clsimp_20261207/fuzz_thr.sh <スレッド数> <名前> [VAR=値 ...]
# 環境変数 ENOMOTO_* は全部外してから回す (既定の道筋)。ログは analysis/fuzzthreads_20261207/fuzz_logs/t<スレッド数>/ (コミットしない)。
# 各本の始めに thrcheck.py で 2 問だけ回し、Model.solve に渡ったスレッド数を印字する (THREADS-SEEN {スレッド数: 回数})。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_THREADS=${1:?スレッド数}; TAG=${2:?名前}; shift 2; for kv in "$@"; do export "$kv"; done
L=analysis/clsimp_20261207/fuzz_logs/$TAG-t$ENOMOTO_MIP_THREADS; mkdir -p $L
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
# CLSIMP の確かめで先に再現できなかった問題の族 (fc_big)
run fuzz_fc_big analysis/lcgleafq_20261207/fuzz_fc_big.py 100 0
# CHECK の失敗と、CLSIMP が走ったか (DIAG の通算の最後の行) を数える
echo "CLSIMP: check failed の行 $(cat $L/*.log | grep -c 'CLSIMP: check failed')、走った台本 $(grep -l '"ran"' $L/*.log | wc -l)"
