#!/bin/bash
# HEURCL の誤答の確かめ (リポジトリの根から: bash analysis/heurcl_20261209/fuzz.sh)。ENOMOTO_* を全部外し、ENOMOTO_MIP_HEURCL=1 (drns) で
# 本当の 1T・4T (ENOMOTO_MIP_THREADS) で回す。組は release021 の fuzz の組 (fuzz_domcol は 2000 問) と、節の学びの多い 0-1 の問題 (fuzz_eqlit)。
# ログは analysis/heurcl_20261209/fuzz_logs/ (コミットしない)。最後の行 (bad ... / done ...) を出す。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_HEURCL=${HC:-1} ENOMOTO_MIP_HEURSTAT=1
[ -n "${PRE:-}" ] && export ENOMOTO_MIP_PRELCG=$PRE
L=${L:-analysis/heurcl_20261209/fuzz_logs}
mkdir -p $L
run() { name=$1; shift; echo "== $name: $*"; env "$@" > $L/$name.log 2>&1; echo "rc=$?"; grep -vE "^(MIP|HEURSTAT)" $L/$name.log | tail -1; }
for t in 1 4; do
  run tiny_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
  run highs_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
  run objint_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/objint_20261112/fuzz_objint.py 1000 0
  run slack_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
  run domcol_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/pregd_20261128/fuzz_domcol.py 2000 0
  run eqlit_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/eqlit_20261209/fuzz_eqlit.py 300 0
  run fc_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_fixed_charge.py 300 0
done
echo all-done
