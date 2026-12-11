#!/bin/bash
# RETEST3 (analysis/retest3_20261211): 試作 PRBDUAL・IMPLAGG・HO4_ACFIX を入れて fuzz 一式を本当のスレッド数で回す
# (analysis/fuzzthreads_20261207/fuzz_default.sh の写しに、symrestart・domcol と、ACFIX の腕では fuzz_acfix を足したもの)。
# リポジトリの根から: bash analysis/retest3_20261211/fuzz.sh <スレッド数> <腕: prb | imp | acf | all>
# 環境変数 ENOMOTO_* は全部外してから腕の印だけ入れる。ログは analysis/retest3_20261211/fuzz_logs/<腕>_t<スレッド数>/ (コミットしない)。
# ACFIX は fuzz では `dte` (d: 双対で固定する正しい形、e: 根の LP の直後に必ず回す (小さい問題は内点法の丸めまで進まない)、
# t: 働いたら 1 行出す)。計測では `d` (README 1 節)。
# 各本の始めに thrcheck.py で 2 問だけ回し、Model.solve に渡ったスレッド数を印字する (THREADS-SEEN {スレッド数: 回数})。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_THREADS=${1:?スレッド数}
ARM=${2:?腕 prb・imp・acf・all}
case $ARM in
  prb) export ENOMOTO_MIP_PRBDUAL=1 ;;
  imp) export ENOMOTO_MIP_IMPLAGG=1 ;;
  acf) export ENOMOTO_MIP_HO4_ACFIX=dte ;;
  all) export ENOMOTO_MIP_PRBDUAL=1 ENOMOTO_MIP_IMPLAGG=1 ENOMOTO_MIP_HO4_ACFIX=dte ;;
  *) echo "腕が違う: $ARM"; exit 2 ;;
esac
L=analysis/retest3_20261211/fuzz_logs/${ARM}_t$ENOMOTO_MIP_THREADS; mkdir -p $L
echo "腕 $ARM: $(env | grep '^ENOMOTO_' | sort | tr '\n' ' ')"
G="env ENOMOTO_MIP_REL_GAP=1e-9"
# run 名前 台本 問題数 [残りの引数...]
run() {
  name=$1; sc=$2; n=$3; shift 3
  # 再起動などで止まったときの続き: 結果の行 (bad ... / done ...) で終わったログのある本は飛ばす
  if [ -f $L/$name.log ] && tail -1 $L/$name.log | grep -qE '^(bad|done) '; then echo "== $name (t$ENOMOTO_MIP_THREADS $ARM): 済み、飛ばす"; tail -1 $L/$name.log; return; fi
  echo "== $name (t$ENOMOTO_MIP_THREADS $ARM): $sc $n $*"
  $G python3 analysis/fuzzthreads_20261207/thrcheck.py $sc 2 "$@" 2>&1 >/dev/null | grep THREADS-SEEN
  $G python3 $sc $n "$@" > $L/$name.log 2>&1; echo "rc=$?"; tail -1 $L/$name.log
}
run fuzz_tiny benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
run fuzz_highs scripts/mip_fuzz_vs_highs.py 300 0
run fuzz_objint analysis/objint_20261112/fuzz_objint.py 1000 0
run fuzz_slack analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
run fuzz_tiny2 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 1000
run fuzz_objint2 analysis/objint_20261112/fuzz_objint.py 1000 5000
run fuzz_slack2 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 5000
run fuzz_bigbound scripts/mip_fuzz_bigbound.py 1000 0
run fuzz_rcbig analysis/prelcg_20261206/fuzz_rcbig.py 1000 0 big
run fuzz_clique scripts/mip_fuzz_clique.py 500 0
run fuzz_fixed_charge scripts/mip_fuzz_fixed_charge.py 500 0
run fuzz_genlazy scripts/mip_fuzz_genlazy.py 500 0
run fuzz_symmetric scripts/mip_fuzz_symmetric.py 200 0
run fuzz_components scripts/mip_fuzz_components.py 200 0
run fuzz_mcf scripts/mip_fuzz_mcf.py 200 0
run fuzz_symrestart analysis/knowstore_20261208/fuzz_symrestart.py 300 0
run fuzz_domcol analysis/pregd_20261128/fuzz_domcol.py 2000 0
case $ARM in acf|all) run fuzz_acfix analysis/highsonly_20261123/fuzz_acfix.py 2000 0 ;; esac
