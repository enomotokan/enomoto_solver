#!/bin/bash
# 倉庫の写し (再スタートの子の前処理の後の `know::rebase`) の試験。親 HEAD5 の依頼 (12-09 夜): 列の代入・集約・再スタートをまたぐ fuzz。
# 読み手 `ENOMOTO_MIP_KNOWREAD=b` (子の木の問題に K1・K2 を入れる) と `r` (持ち越しの節を K2 から) を開け、再スタートを早めて回す。
# 写しで意味の変わった列 (代入・平行列の併合・尺度) の知識を残すと、子の問題が締まりすぎて誤答になる。
# 使い方: リポジトリの根から bash analysis/knowstore_20261208/fuzz_knowmap.sh <腕>   腕: b (KNOWREAD=rb、LEARN2 re・SCCEQ r) / off (KNOWREAD なし、比べ用)
#   / X (b に試しの X: 写しを飛ばす。誤答が出れば、この fuzz が写しの誤りを捕まえる力があることの確かめ)。スレッド数は THREADS (既定 "1 4")
# 止まっても OUT=出力 で続きから回る。ログは analysis/knowstore_20261208/fuzz_logs/knowmap_<腕>/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
A=${1:?b か off}
K=""; [ "$A" = b ] && K="ENOMOTO_MIP_KNOWREAD=rb ENOMOTO_MIP_LEARN2=re ENOMOTO_MIP_SCCEQ=r"
[ "$A" = X ] && K="ENOMOTO_MIP_KNOWREAD=rbX ENOMOTO_MIP_LEARN2=re ENOMOTO_MIP_SCCEQ=r"
# T・XT: 再スタートの前に全部の列の大域の境界を K1 に書く試し T を足す (写しを使う / 飛ばす)
[ "$A" = T ] && K="ENOMOTO_MIP_KNOWREAD=rbT ENOMOTO_MIP_LEARN2=re ENOMOTO_MIP_SCCEQ=r"
[ "$A" = XT ] && K="ENOMOTO_MIP_KNOWREAD=rbXT ENOMOTO_MIP_LEARN2=re ENOMOTO_MIP_SCCEQ=r"
L=analysis/knowstore_20261208/fuzz_logs/knowmap_$A; mkdir -p $L
SR="ENOMOTO_MIP_KNOWSCOPE=1 ENOMOTO_MIP_TREE_RESTART=force ENOMOTO_T_MIP_RESTART_FIRST_FAC=0 ENOMOTO_T_MIP_RESTART_FAC=0 ENOMOTO_T_MIP_TREE_RESTART_FIRST=20 ENOMOTO_T_MIP_TREE_RESTART_EVERY=10 ENOMOTO_T_MIP_TREE_RESTART_FIX_FRAC=0"
G="ENOMOTO_MIP_REL_GAP=1e-9"
run() {
  name=$1; shift
  if [ -n "${OUT:-}" ] && grep -q "^== $name " "$OUT" && awk -v n="== $name " 'index($0,n)==1{f=1;next} f&&/^(bad|done) /{print "x";exit} /^== /{f=0}' "$OUT" | grep -q x; then return; fi
  echo "== $name ($A): $*"; env $K $SR "$@" > $L/$name.log 2>&1; echo "rc=$?"; grep -E "^bad|^done" $L/$name.log | tail -1
}
for t in ${THREADS:-1 4}; do
  run highs_t$t ENOMOTO_MIP_THREADS=$t $G python3 scripts/mip_fuzz_vs_highs.py 500 0
  run fc_t$t ENOMOTO_MIP_THREADS=$t $G python3 scripts/mip_fuzz_fixed_charge.py 300 0
  run bigm_t$t ENOMOTO_MIP_THREADS=$t $G python3 scripts/mip_fuzz_bigm.py 300 0
  run objint_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/objint_20261112/fuzz_objint.py 1000 0
  run slack_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
  run rcbig_t$t ENOMOTO_MIP_THREADS=$t $G python3 analysis/prelcg_20261206/fuzz_rcbig.py 500 0 big
  run clique_t$t ENOMOTO_MIP_THREADS=$t $G python3 scripts/mip_fuzz_clique.py 300 0
  run mcf_t$t ENOMOTO_MIP_THREADS=$t $G python3 scripts/mip_fuzz_mcf.py 200 0
  run symrestart_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/knowstore_20261208/fuzz_symrestart.py 200 0
done
