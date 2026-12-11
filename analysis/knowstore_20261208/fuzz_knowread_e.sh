#!/bin/bash
# 読み手 `ENOMOTO_MIP_KNOWREAD=e` (木の LCG の探索役の含意の表・EQLIT の材料に K2 の組を足す) の fuzz。リポジトリの根から:
#   bash analysis/knowstore_20261208/fuzz_knowread_e.sh <eq|e>
#   eq = PRELCG=A・EQLIT=1 (探索役を前処理から持ち越し、同値をまとめる) に e を足す、e = 既定に e だけ足す。
# 本当の 1T・4T (THREADS で絞れる)。symrestart の再スタートの数は診断 KNOWSCOPE=1 の行から数える (前は付け忘れて 0 と出ていた)。止まっても OUT=出力 で続きから回る。ログは fuzz_logs/knowread_e_<腕>/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
A=${1:?eq か e}
K="ENOMOTO_MIP_KNOWREAD=e"; [ "$A" = eq ] && K="$K ENOMOTO_MIP_PRELCG=A ENOMOTO_MIP_EQLIT=1"
L=analysis/knowstore_20261208/fuzz_logs/knowread_e_$A; mkdir -p $L
SR="ENOMOTO_MIP_KNOWSCOPE=1 ENOMOTO_MIP_TREE_RESTART=force ENOMOTO_T_MIP_RESTART_FIRST_FAC=0 ENOMOTO_T_MIP_RESTART_FAC=0 ENOMOTO_T_MIP_TREE_RESTART_FIRST=20 ENOMOTO_T_MIP_TREE_RESTART_EVERY=10 ENOMOTO_T_MIP_TREE_RESTART_FIX_FRAC=0"
run() {
  name=$1; shift
  # ONLY=名前の一部 なら、それを含む本だけ回す (symrestart の再スタートの数え直し用)
  case "$name" in *"${ONLY:-}"*) ;; *) return ;; esac
  if [ -n "${OUT:-}" ] && grep -q "^== $name " "$OUT" && awk -v n="== $name " 'index($0,n)==1{f=1;next} f&&/^(bad|done) /{print "x";exit} /^== /{f=0}' "$OUT" | grep -q x; then return; fi
  echo "== $name ($A): $*"; env $K "$@" > $L/$name.log 2>&1; echo "rc=$?"; grep -E "^bad|^done" $L/$name.log | tail -1
}
for t in ${THREADS:-1 4}; do
  run eqlit_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/eqlit_20261209/fuzz_eqlit.py 300 0
  run highs_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300 0
  run objint_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/objint_20261112/fuzz_objint.py 1000 0
  run clique_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_clique.py 500 0
  run rcbig_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 analysis/prelcg_20261206/fuzz_rcbig.py 500 0
  run symrestart_t$t $SR ENOMOTO_MIP_THREADS=$t python3 analysis/knowstore_20261208/fuzz_symrestart.py 300 0
done
