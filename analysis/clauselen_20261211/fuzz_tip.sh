#!/bin/bash
# fuzz_tip.sh: fuzz.sh と同じ一式で、symrestart を 100 本ずつ 3 つに分けたもの (1 本の上限 6900 秒に収めるため、12/22 の先端の確かめ)。
# CLAUSELEN=lt (渡す節の長さを成果/手間で選ぶ試作、既定は切) を入れて fuzz 一式を本当のスレッド数で回す。リポジトリの根から:
#   bash analysis/clauselen_20261211/fuzz_tip.sh <スレッド数> [入れる旗 (既定 ENOMOTO_MIP_CLAUSELEN=lt)]
# 一式は analysis/knowstore_20261208/fuzz_knowread_cq.sh と同じ 15 本に、symrestart (木の再スタートを強いる) と domcol と eqlit を足したもの。
# 環境変数 ENOMOTO_* は全部外してから旗だけ入れる。OUT=前の出力 を渡すと、rc= まで済んだ本を飛ばす。ログは fuzz_logs/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_THREADS=${1:?スレッド数}
for kv in ${2:-ENOMOTO_MIP_CLAUSELEN=lt}; do export "$kv"; done
L=analysis/clauselen_20261211/fuzz_logs/t$ENOMOTO_MIP_THREADS; mkdir -p $L
G="env ENOMOTO_MIP_REL_GAP=1e-9"
SR="ENOMOTO_MIP_KNOWSCOPE=1 ENOMOTO_MIP_TREE_RESTART=force ENOMOTO_T_MIP_RESTART_FIRST_FAC=0 ENOMOTO_T_MIP_RESTART_FAC=0 ENOMOTO_T_MIP_TREE_RESTART_FIRST=20 ENOMOTO_T_MIP_TREE_RESTART_EVERY=10 ENOMOTO_T_MIP_TREE_RESTART_FIX_FRAC=0"
run() {
  name=$1; sc=$2; n=$3; shift 3
  if [ -n "${OUT:-}" ] && awk -v n="== $name " 'index($0,n)==1{f=1;next} f&&/^rc=/{print "x";exit} /^== /{f=0}' "$OUT" | grep -q x; then return; fi
  echo "== $name (t$ENOMOTO_MIP_THREADS): $sc $n $*"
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
run fuzz_eqlit analysis/eqlit_20261209/fuzz_eqlit.py 300 0
run fuzz_domcol analysis/pregd_20261128/fuzz_domcol.py 2000 0
G="env $SR ENOMOTO_MIP_REL_GAP=1e-9" run fuzz_symrestart_a analysis/knowstore_20261208/fuzz_symrestart.py 100 0
G="env $SR ENOMOTO_MIP_REL_GAP=1e-9" run fuzz_symrestart_b analysis/knowstore_20261208/fuzz_symrestart.py 100 100
G="env $SR ENOMOTO_MIP_REL_GAP=1e-9" run fuzz_symrestart_c analysis/knowstore_20261208/fuzz_symrestart.py 100 200
