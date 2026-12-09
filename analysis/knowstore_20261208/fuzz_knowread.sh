#!/bin/bash
# 段 2 の読み手 `ENOMOTO_MIP_KNOWREAD=r` (再スタートで持ち越す長さ 2 の節を K2 から読む) の fuzz。リポジトリの根から:
#   bash analysis/knowstore_20261208/fuzz_knowread.sh <r|old>   (r = K2 から読む、old = 前の形 (自分のスレッドの learned2))
# どちらも持ち越しの道を開ける (LEARN2 re・SCCEQ r) うえで、再スタートを早める (fuzz_symrestart.sh と同じ) か、暫定解を渡さず子に
# 引き継ぐものだけの打ち切り値を渡す (fuzz_know.sh の restart と同じ)。本当の 1T・4T。止まっても OUT=出力 で続きから回る。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
A=${1:?r か old}
K=""; [ "$A" = r ] && K="ENOMOTO_MIP_KNOWREAD=r"
L=analysis/knowstore_20261208/fuzz_logs/knowread_$A; mkdir -p $L
OPEN="ENOMOTO_MIP_LEARN2=re ENOMOTO_MIP_SCCEQ=r"
SR="ENOMOTO_MIP_TREE_RESTART=force ENOMOTO_T_MIP_RESTART_FIRST_FAC=0 ENOMOTO_T_MIP_RESTART_FAC=0 ENOMOTO_T_MIP_TREE_RESTART_FIRST=20 ENOMOTO_T_MIP_TREE_RESTART_EVERY=10 ENOMOTO_T_MIP_TREE_RESTART_FIX_FRAC=0"
RST="ENOMOTO_MIP_KNOWTEST=l ENOMOTO_MIP_RESTART_NO_INCUMBENT=1 ENOMOTO_MIP_LCG1=k ENOMOTO_T_MIP_RESTART_FIRST_FAC=0 ENOMOTO_T_MIP_RESTART_FAC=0"
run() {
  name=$1; shift
  if [ -n "${OUT:-}" ] && grep -q "^== $name " "$OUT" && awk -v n="== $name " 'index($0,n)==1{f=1;next} f&&/^(bad|done) /{print "x";exit} /^== /{f=0}' "$OUT" | grep -q x; then return; fi
  echo "== $name ($A): $*"; env $K $OPEN "$@" > $L/$name.log 2>&1; echo "rc=$?"; grep -E "^bad|^done" $L/$name.log | tail -1
}
for t in 1 4; do
  run symrestart_t$t $SR ENOMOTO_MIP_THREADS=$t python3 analysis/knowstore_20261208/fuzz_symrestart.py 300 0
  run symmetric2_t$t $SR ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 300 0 2
  run rst_objint_t$t $RST ENOMOTO_MIP_THREADS=$t python3 analysis/objint_20261112/fuzz_objint.py 1000 0
  run rst_highs_t$t $RST ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 500 0
  run rst_rcbig_t$t $RST ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 analysis/prelcg_20261206/fuzz_rcbig.py 500 0
  run rst_clique_t$t $RST ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_clique.py 500 0
done
