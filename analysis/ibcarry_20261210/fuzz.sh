#!/bin/bash
# IBCARRY の誤答の確かめ (リポジトリの根から: bash analysis/ibcarry_20261210/fuzz.sh)。ENOMOTO_* を全部外し、ENOMOTO_MIP_IBCARRY=1 と
# 再スタートを早める設定 (knowstore の fuzz_symrestart.sh と同じ R) で、本当の 1T・4T (ENOMOTO_MIP_THREADS) で回す。
# 組は HEURCL・LRNCUT の fuzz の組 + 対称性のある問題 (symmetric の 2 つ目の型) + knowstore の fuzz_symrestart.py。
# ログは analysis/ibcarry_20261210/fuzz_logs/ (コミットしない)。最後の行 (bad ... / done ...) を出す。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_IBCARRY=${IC:-1}
R="ENOMOTO_MIP_TREE_RESTART=force ENOMOTO_T_MIP_RESTART_FIRST_FAC=0 ENOMOTO_T_MIP_RESTART_FAC=0 ENOMOTO_T_MIP_TREE_RESTART_FIRST=20 ENOMOTO_T_MIP_TREE_RESTART_EVERY=10 ENOMOTO_T_MIP_TREE_RESTART_FIX_FRAC=0"
L=${L:-analysis/ibcarry_20261210/fuzz_logs}
mkdir -p $L
run() { name=$1; shift; echo "== $name: $*"; env $R "$@" > $L/$name.log 2>&1; echo "rc=$?"; grep -E "^(bad|done|BAD|REFBAD)" $L/$name.log | tail -3; }
for t in 1 4; do
  run tiny_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
  run highs_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
  run objint_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/objint_20261112/fuzz_objint.py 1000 0
  run slack_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
  run domcol_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/pregd_20261128/fuzz_domcol.py 2000 0
  run eqlit_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/eqlit_20261209/fuzz_eqlit.py 300 0
  run fc_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_fixed_charge.py 300 0
  run sym2_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 300 0 2
  run symrestart_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/knowstore_20261208/fuzz_symrestart.py 300 0
done
echo all-done
