#!/bin/bash
# Dom-1 の確かめ (README 8 節): 対称性があり再スタートの起きる問題の fuzz を、再スタートを早める設定で本当の 1T・4T で回す。
# 使い方: bash analysis/knowstore_20261208/fuzz_symrestart.sh 問題数 > analysis/knowstore_20261208/fuzz_symrestart.out
# 再スタートを早める設定: 根の再スタートの固定の割合の閾値 0 (1 本でも固定されれば)、木の中の再スタートを固定の数を問わず (`force`)、
# 20 ノードから 10 ノードおきに判定。KNOWSCOPE は再スタートの数と、再スタートの前処理の支配の固定が対称性の表の列に当たった数を読むため
cd "$(dirname "$0")/../.."
N=${1:-300}
R="ENOMOTO_MIP_KNOWSCOPE=1 ENOMOTO_MIP_TREE_RESTART=force ENOMOTO_T_MIP_RESTART_FIRST_FAC=0 ENOMOTO_T_MIP_RESTART_FAC=0 ENOMOTO_T_MIP_TREE_RESTART_FIRST=20 ENOMOTO_T_MIP_TREE_RESTART_EVERY=10 ENOMOTO_T_MIP_TREE_RESTART_FIX_FRAC=0"
for t in ${THREADS:-1 4}; do
  echo "== symrestart_t$t: $R ENOMOTO_MIP_THREADS=$t python3 analysis/knowstore_20261208/fuzz_symrestart.py $N 0"
  env $R ENOMOTO_MIP_THREADS=$t python3 analysis/knowstore_20261208/fuzz_symrestart.py "$N" 0 2>/dev/null; echo "rc=$?"
  echo "== symmetric2_t$t: $R ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py $N 0 2"
  env $R ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py "$N" 0 2 2>/dev/null | grep -v '^ \|^ENOMOTO\|^Author\|^For opt\|^Problem\|^Presolve\|^Root\|^Result\|^Solving\|^Restart\|^$'; echo "rc=$?"
done
