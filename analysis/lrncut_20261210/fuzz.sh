#!/bin/bash
# LRNCUT 段 2 (a) の誤答の確かめ (リポジトリの根から: bash analysis/lrncut_20261210/fuzz.sh)。ENOMOTO_* を全部外し、ENOMOTO_MIP_LRNCUT=${LC:-1} と
# 前処理の LCG (PRELCG=APQJUK、1T は ROOTLCG=l も) で根に学んだ節があるようにして、本当の 1T・4T (ENOMOTO_MIP_THREADS) で回す。
# 組は HEURCL の fuzz と同じ。ログは analysis/lrncut_20261210/fuzz_logs/ (コミットしない)。最後の行 (bad ... / done ...) を出す。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_LRNCUT=${LC:-1} ENOMOTO_MIP_PRELCG=APQJUK ENOMOTO_MIP_ROOTLPP=tw
L=${L:-analysis/lrncut_20261210/fuzz_logs}
mkdir -p $L
run() { name=$1; shift; echo "== $name: $*"; env "$@" > $L/$name.log 2>&1; echo "rc=$?"; grep -vE "^(MIP|LCG|LRN)" $L/$name.log | tail -1; }
for t in 1 4; do
  R=""; [ $t = 1 ] && R="ENOMOTO_MIP_ROOTLCG=l"
  run tiny_t$t ENOMOTO_MIP_THREADS=$t $R ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
  run highs_t$t ENOMOTO_MIP_THREADS=$t $R ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
  run objint_t$t ENOMOTO_MIP_THREADS=$t $R python3 analysis/objint_20261112/fuzz_objint.py 1000 0
  run slack_t$t ENOMOTO_MIP_THREADS=$t $R python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
  run domcol_t$t ENOMOTO_MIP_THREADS=$t $R python3 analysis/pregd_20261128/fuzz_domcol.py 2000 0
  run eqlit_t$t ENOMOTO_MIP_THREADS=$t $R python3 analysis/eqlit_20261209/fuzz_eqlit.py 300 0
  run fc_t$t ENOMOTO_MIP_THREADS=$t $R ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_fixed_charge.py 300 0
  run sym_t$t ENOMOTO_MIP_THREADS=$t $R ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 200 0
done
echo all-done
