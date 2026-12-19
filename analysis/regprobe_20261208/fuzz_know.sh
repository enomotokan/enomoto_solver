#!/bin/bash
# 段 0b の確かめが誤答を防ぐかを見る fuzz (打ち切り値つきの知識を緩い読み手に渡す型)。リポジトリの根から:
#   bash analysis/regprobe_20261208/fuzz_know.sh <0|1> [REGPROBE の値] [PRELCG の値]   (ENOMOTO_MIP_KNOWGUARD: 0 = 確かめなし (前の形)、1 = 既定)
# 型 (試し ENOMOTO_MIP_KNOWTEST、[`src/mip/knowscope.rs`] の test):
#   lcgrej: 4T、木が LCG の専用スレッドの解を受け取らない (`r`)。LCG の打ち切り値が木より締まった状態で、LCG の節・閉じた印が木に来る。
#   restart: 再スタートを強いて (閾値の割合 0)、暫定解を渡さず (RESTART_NO_INCUMBENT)、子に引き継ぐものだけの打ち切り値を渡す (`l`)。
#            打ち切り値つきの知識を持ち越す道を全部開ける (LEARN2 r・e、SCCEQ r、LCG1 k)。1T と 4T。
# ログは analysis/knowstore_20261208/fuzz_logs/know_g<0|1>/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_KNOWGUARD=${1:?0 か 1}
# analysis/knowstore_20261208/fuzz_know.sh の写し。試作 ENOMOTO_MIP_REGPROBE=$2 (既定 picluw)・ENOMOTO_MIP_PRELCG=$3 (既定 A) を足す
export ENOMOTO_MIP_REGPROBE=${2:-picluw}; [ "${3:-A}" != 0 ] && export ENOMOTO_MIP_PRELCG=${3:-A}
L=analysis/regprobe_20261208/fuzz_logs/know_g${ENOMOTO_MIP_KNOWGUARD}_$ENOMOTO_MIP_REGPROBE; mkdir -p $L
RST="ENOMOTO_MIP_KNOWTEST=l ENOMOTO_MIP_RESTART_NO_INCUMBENT=1 ENOMOTO_MIP_LEARN2=re ENOMOTO_MIP_SCCEQ=r ENOMOTO_MIP_LCG1=k ENOMOTO_T_MIP_RESTART_FIRST_FAC=0 ENOMOTO_T_MIP_RESTART_FAC=0"
run() { name=$1; shift; echo "== $name (guard $ENOMOTO_MIP_KNOWGUARD): $*"; env "$@" > $L/$name.log 2>&1; echo "rc=$?"; grep -E "^bad|^done" $L/$name.log | tail -1; }
for t in 4; do
  run lcgrej_objint_t$t ENOMOTO_MIP_KNOWTEST=r ENOMOTO_MIP_THREADS=$t python3 analysis/objint_20261112/fuzz_objint.py 1000 0
  run lcgrej_highs_t$t ENOMOTO_MIP_KNOWTEST=r ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 500 0
  run lcgrej_fc_t$t ENOMOTO_MIP_KNOWTEST=r ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_fixed_charge.py 300 0
  run lcgrej_rcbig_t$t ENOMOTO_MIP_KNOWTEST=r ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 analysis/prelcg_20261206/fuzz_rcbig.py 500 0
done
for t in 1 4; do
  run restart_objint_t$t $RST ENOMOTO_MIP_THREADS=$t python3 analysis/objint_20261112/fuzz_objint.py 1000 0
  run restart_highs_t$t $RST ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 1000 0
  run restart_sym_t$t $RST ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 200 0
  run restart_rcbig_t$t $RST ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 analysis/prelcg_20261206/fuzz_rcbig.py 500 0
done
