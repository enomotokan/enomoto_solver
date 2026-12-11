#!/bin/bash
# CWREFIT (CONFBUMP=b の既定化の確かめ): symrestart を 10 種ずつ、1 区切り 600 秒の上限で回す (300 種を 1 回で回すと 2 時間で終わらなかったため)。TH=1 か 4。rc は grep の値 (1 なら出力なし = 上限)
# 使い方 (リポジトリの根から): PYX=<組んだ enomoto_solver の置き場> FUZZ_VENV=<venv> TH=1 bash analysis/cwrefit_20261210/fuzz_symrestart_chunks.sh > 出力
cd "$(dirname "$0")/../.."
for v in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $v; done
export PYTHONPATH=$PWD/analysis/prelcg_20261206/thr:${PYX:?} PATH=${FUZZ_VENV:-$PWD/.venv}/bin:$PATH OPENBLAS_NUM_THREADS=1
R="ENOMOTO_MIP_KNOWSCOPE=1 ENOMOTO_MIP_TREE_RESTART=force ENOMOTO_T_MIP_RESTART_FIRST_FAC=0 ENOMOTO_T_MIP_RESTART_FAC=0 ENOMOTO_T_MIP_TREE_RESTART_FIRST=20 ENOMOTO_T_MIP_TREE_RESTART_EVERY=10 ENOMOTO_T_MIP_TREE_RESTART_FIX_FRAC=0"
TH=${TH:-1}
for s in $(seq ${FROM:-0} 10 290); do
  t0=$(date +%s)
  out=$(env $R ENOMOTO_MIP_THREADS=$TH timeout 600 python3 analysis/knowstore_20261208/fuzz_symrestart.py 10 $s 2>/dev/null | grep "^bad\|^seed.*highs")
  echo "seeds $s-$((s+9)) rc=$? $(( $(date +%s)-t0 ))s: $out"
done
