#!/bin/bash
# HOTFIX4 の確かめ (リポジトリの根から: bash analysis/hotfix4_20261211/fuzz.sh、highsfix_20261211/fuzz.sh と同じ組)。ENOMOTO_* を全部外し、本当の 1T・4T で回す。
# fuzz_smallcoef (この件の型、種 0〜1999) と、既存の fuzz 一式 (LRNCUT・IBCARRY の fuzz と同じ組)。比べ先の highspy は PYTHONPATH の
# /root/hs116 (1.16.1) を前に置く (無ければ台の版)。ログは analysis/hotfix4_20261211/fuzz_logs/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
source .venv/bin/activate
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export PYTHONPATH=/tmp/claude-0/-home-user-enomoto-solver/bd5a46ac-8ff9-5b08-a008-d1cf7563b4a5/scratchpad/inst-${VER:-after}:/root/hs116
export OPENBLAS_NUM_THREADS=1
L=${L:-analysis/hotfix4_20261211/fuzz_logs}
mkdir -p $L
run() { name=$1; shift; echo "== $name: $*"; env "$@" > $L/$name.log 2>&1; echo "rc=$?"; grep -E "^(HIGHSPY|bad|done|BAD|REFBAD)" $L/$name.log | tail -6; }
for t in ${TS:-1 4}; do
  run smallcoef_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 analysis/highsfix_20261211/fuzz_smallcoef.py 2000 0
  run tiny_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
  run highs_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
  run objint_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/objint_20261112/fuzz_objint.py 1000 0
  run slack_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
  run domcol_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/pregd_20261128/fuzz_domcol.py 2000 0
  run eqlit_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/eqlit_20261209/fuzz_eqlit.py 300 0
  run fc_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_fixed_charge.py 300 0
  run bigbound_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_bigbound.py 300 0
  run bigm_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_bigm.py 300 0
  run sym2_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 300 0 2
  run symrestart_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/knowstore_20261208/fuzz_symrestart.py 200 0
done
echo all-done
