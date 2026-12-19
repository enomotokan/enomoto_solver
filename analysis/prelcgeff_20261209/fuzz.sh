#!/bin/bash
# PRELCG を既定にするかの判断材料の fuzz (analysis/regprobe_20261208/fuzz.sh の写し、REGPROBE は使わない): ENOMOTO_MIP_PRELCG=$2 (0 なら既定のまま)。
# 最後に既知の解での確かめ (analysis/linlearn_20261207/fuzz_check.py、LINLEARN は切) と、EQLIT の fuzz (analysis/eqlit_20261209/fuzz_eqlit.py、
# PRELCG は同じ値) も回す。
# リポジトリの根から: bash analysis/prelcgeff_20261209/fuzz.sh <スレッド数> [PRELCG の値 (0)] [ROOTLCG の値 (0)] [ROOTRESTART2 の値 (0)]
# ログは analysis/prelcgeff_20261209/fuzz_logs/ (コミットしない)。
# 各本の始めに thrcheck.py で 2 問だけ回し、Model.solve に渡ったスレッド数を印字する (THREADS-SEEN {スレッド数: 回数})。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_THREADS=${1:?スレッド数}
P=${2:-0}; [ "$P" != 0 ] && export ENOMOTO_MIP_PRELCG=$P
# 3 番目: ENOMOTO_MIP_ROOTLCG の値 (0 なら切)、4 番目: ENOMOTO_MIP_ROOTRESTART2 の値 (0 なら切)
R=${3:-0}; [ "$R" != 0 ] && export ENOMOTO_MIP_ROOTLCG=$R
E2=${4:-0}; [ "$E2" != 0 ] && export ENOMOTO_MIP_ROOTRESTART2=$E2
# 5 番目 (任意): ほかの環境変数を `名前=値,名前=値` で足す (例 ENOMOTO_MIP_CLQEXT_CAP=0)。ログの置き場の名前にも付ける
X=${5:-}; XT=""
if [ -n "$X" ]; then IFS=',' read -ra XA <<< "$X"; for kv in "${XA[@]}"; do export "$kv"; done; XT="_$(echo "$X" | tr ',=' '__')"; fi
L=analysis/prelcgeff_20261209/fuzz_logs/${P}_${R}_${E2}${XT}_t$ENOMOTO_MIP_THREADS; mkdir -p $L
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
# 既知の解での確かめ (HiGHS の最適解をデバッグ解にする。LINLEARN は切にして外の行だけを確かめる)
echo "== fuzz_check (t$ENOMOTO_MIP_THREADS)"
ENOMOTO_MIP_LINLEARN=0 python3 analysis/linlearn_20261207/fuzz_check.py 1000 0 > $L/fuzz_check.log 2>&1; echo "rc=$?"
grep -v "^LINLEARN_EXT" $L/fuzz_check.log | tail -1
grep "^LINLEARN_EXT" $L/fuzz_check.log | awk '{a+=$3; c+=$7; t+=$9; k=$15; b=$17} END {print "LINLEARN_EXT sum: added", a, "conflicts", c, "tightened", t, "checked (process total)", k, "bad", b}'
grep -c "reduced-cost row cuts off" $L/fuzz_check.log
# EQLIT の fuzz (PRELCG は同じ値。EQLIT は既定のまま)
run fuzz_eqlit analysis/eqlit_20261209/fuzz_eqlit.py 300 0
