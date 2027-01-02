#!/bin/bash
# KNOWCLOSE の fuzz。リポジトリの根から: bash analysis/knowclose_20270102/fuzz.sh <ENOMOTO_MIP_KNOWCLOSE の値> <組> [KNOWGUARD の値、既定 1]
# 組: rej (4T、木が LCG のスレッドの解を断る KNOWTEST=r) / rootrej (1T、根の LP の合間の LCG の解を断る KNOWTEST=q) /
#     第 4 引数は ENOMOTO_MIP_KNOWEND の値 (既定 0)。
#     rst1・rst4 (再スタートで暫定解を渡さない KNOWTEST=l、knowstore_20261208/fuzz_know.sh と同じ) / def1・def4 (試しなし)
# ログは analysis/knowclose_20270102/fuzz_logs/ (コミットしない)
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_KNOWCLOSE=${1:?値} ENOMOTO_MIP_KNOWGUARD=${3:-1} OPENBLAS_NUM_THREADS=1
export ENOMOTO_MIP_KNOWEND=${4:-0}
export PYTHONPATH=${PYTHONPATH:-$PWD/python}
K=$2; L=analysis/knowclose_20270102/fuzz_logs/k$1_g${ENOMOTO_MIP_KNOWGUARD}_e$ENOMOTO_MIP_KNOWEND; mkdir -p $L
RST="ENOMOTO_MIP_KNOWTEST=l ENOMOTO_MIP_RESTART_NO_INCUMBENT=1 ENOMOTO_MIP_LEARN2=re ENOMOTO_MIP_SCCEQ=r ENOMOTO_MIP_LCG1=k ENOMOTO_T_MIP_RESTART_FIRST_FAC=0 ENOMOTO_T_MIP_RESTART_FAC=0"
G=ENOMOTO_MIP_REL_GAP=1e-9
case $K in
  rej) E="ENOMOTO_MIP_KNOWTEST=r ENOMOTO_MIP_THREADS=4";;
  rootrej) E="ENOMOTO_MIP_KNOWTEST=q ENOMOTO_MIP_THREADS=1";;
  rst1) E="$RST ENOMOTO_MIP_THREADS=1";;
  rst4) E="$RST ENOMOTO_MIP_THREADS=4";;
  def1) E="ENOMOTO_MIP_THREADS=1";;
  def4) E="ENOMOTO_MIP_THREADS=4";;
esac
run() { name=$K.$1; shift; env $E "$@" > $L/$name.log 2>&1; echo "$name KNOWCLOSE=$ENOMOTO_MIP_KNOWCLOSE KNOWGUARD=$ENOMOTO_MIP_KNOWGUARD KNOWEND=$ENOMOTO_MIP_KNOWEND rc=$? $(grep -E '^bad|^done' $L/$name.log | tail -1 | cut -c1-120)"; }
run objint python3 analysis/objint_20261112/fuzz_objint.py 1000 0
run highs $G python3 scripts/mip_fuzz_vs_highs.py 1000 0
run fc $G python3 scripts/mip_fuzz_fixed_charge.py 300 0
run sym $G python3 scripts/mip_fuzz_symmetric.py 200 0
run rcbig $G python3 analysis/prelcg_20261206/fuzz_rcbig.py 500 0
# 許容ギャップが残る設定 (既定の 1e-4) でも
run gap python3 analysis/knowclose_20270102/fuzz_gap.py 1000 5000
