#!/bin/bash
# (analysis/cutclq_20261209/fuzz2.sh の写し) 知識の倉庫の読み手 KNOWREAD=c (クリークの表に K2) とクリークの表を使うカットの試作 (CUTCLQ・GUBCOVER・CMIRCLQ) を一緒に入れて fuzz 一式を本当のスレッド数で回す。
# リポジトリの根から: bash analysis/knowstore_20261208/fuzz_knowread_cq.sh <スレッド数> [入れる旗]
# 環境変数 ENOMOTO_* は全部外してから 旗だけ入れる。ログは analysis/knowstore_20261208/fuzz_logs/knowread_cq/t<スレッド数>/ (コミットしない)。
# 各本の始めに thrcheck.py で 2 問だけ回し、Model.solve に渡ったスレッド数を印字する (THREADS-SEEN {スレッド数: 回数})。
# CUTCLQ などは、打ち切り値に頼りうる学んだ組 (LEARN2 t・r) が表にあるときは使わない決まりだが、KNOWREAD=c はその門を通らずに K2 (札 Below(u)、今の上限 ≤ u のもの) を表に入れる。
# その組み合わせで答えが変わらないことの確かめ (12-10)。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_THREADS=${1:?スレッド数}
for kv in ${2:-ENOMOTO_MIP_KNOWREAD=c ENOMOTO_MIP_CUTCLQ=1 ENOMOTO_MIP_GUBCOVER=1 ENOMOTO_MIP_CMIRCLQ=1}; do export "$kv"; done
L=analysis/knowstore_20261208/fuzz_logs/knowread_cq/t$ENOMOTO_MIP_THREADS; mkdir -p $L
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
