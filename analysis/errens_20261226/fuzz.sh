#!/bin/bash
# 試作 ENOMOTO_MIP_ERRENS=ra の fuzz 一式 (analysis/fuzzthreads_20261207/fuzz_default.sh の写し)。元: 既定の道筋の fuzz 一式を、本当のスレッド数で回す (台本が ENOMOTO_MIP_THREADS を threads として Model.solve に渡すように直した後)。
# losers_20261225/errens/fuzz.sh の写し (今の版の build を PYTHONPATH で読み、ERRENS が働いた回数も数える): bash analysis/errens_20261226/fuzz.sh <スレッド数> <作業木>
# 環境変数 ENOMOTO_* は全部外してから回す (既定の道筋)。ログは analysis/fuzzthreads_20261207/fuzz_logs/t<スレッド数>/ (コミットしない)。
# 各本の始めに thrcheck.py で 2 問だけ回し、Model.solve に渡ったスレッド数を印字する (THREADS-SEEN {スレッド数: 回数})。
set -u
cd "$(dirname "$0")/../.."  # リポジトリの根
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_THREADS=${1:?スレッド数}
export ENOMOTO_MIP_ERRENS=ra ENOMOTO_MIP_LOG=1
export PYTHONPATH=${2:?build した作業木}/python
python3 -c "import enomoto_solver; print(enomoto_solver.__file__)"

L=/tmp/claude-0/s/626640800549/scratchpad/errens_fuzz_logs/t$ENOMOTO_MIP_THREADS; mkdir -p $L
G="env ENOMOTO_MIP_REL_GAP=1e-9"
# run 名前 台本 問題数 [残りの引数...]
run() {
  name=$1; sc=$2; n=$3; shift 3
  echo "== $name (t$ENOMOTO_MIP_THREADS): $sc $n $*"
  $G python3 analysis/fuzzthreads_20261207/thrcheck.py $sc 2 "$@" 2>&1 >/dev/null | grep THREADS-SEEN
  $G python3 $sc $n "$@" 2> >(grep -a "ERRENS" > $L/$name.err) > $L/$name.log; echo "rc=$?"; tail -1 $L/$name.log
  sleep 1; echo "先回し $(grep -c 'heuristics first' $L/$name.err)、判定だけ $(grep -c 'restart now' $L/$name.err)"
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
