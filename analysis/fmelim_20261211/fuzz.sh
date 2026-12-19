#!/bin/bash
# FMELIM の正しさの確かめ (リポジトリの根から: bash analysis/fmelim_20261211/fuzz.sh)。ENOMOTO_* を全部外し、ENOMOTO_MIP_FMELIM=1
# (と診断 ENOMOTO_DEBUG_FMELIM=1、消した列の行を数えるため) を付けて、本当の 1T・4T (ENOMOTO_MIP_THREADS) で回す。
# 組は HEURCL・LRNCUT の fuzz と同じ 8 本 + 大 M の fuzz + FM 消去が効く形の fuzz (fuzz_fm.py)。ログは analysis/fmelim_20261211/fuzz_logs/
# (コミットしない)。各組の最後の行と、FM 消去が列を消した回数を出す。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_FMELIM=1 ENOMOTO_DEBUG_FMELIM=1
L=${L:-analysis/fmelim_20261211/fuzz_logs}
mkdir -p $L
run() { name=$1; shift; echo "== $name: $*"; env "$@" > $L/$name.log 2>&1; echo "rc=$? FM で列を消した回 $(grep -c 'FMELIM: columns [1-9]' $L/$name.log)"; grep -vE "^(MIP|LCG|LRN|FMELIM|Problem|Presolve|Result|HIGHSPY)" $L/$name.log | tail -1; }
for t in 1 4; do
  run fm_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/fmelim_20261211/fuzz_fm.py 3000 0
  run tiny_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
  run highs_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
  run objint_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/objint_20261112/fuzz_objint.py 1000 0
  run slack_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
  run domcol_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/pregd_20261128/fuzz_domcol.py 2000 0
  run eqlit_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/eqlit_20261209/fuzz_eqlit.py 300 0
  run fc_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_fixed_charge.py 300 0
  run sym_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 200 0
  run bigm_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_bigm.py 500 0
done
echo all-done
