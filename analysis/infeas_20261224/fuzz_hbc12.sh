#!/bin/bash
# HEURBAL=1 と c12 (CUTINF=1・INFCHK_NOHEUR=1) を合わせた形の誤答の確かめ (analysis/cleanup_20261223/fuzz_def.sh の写し)。
# ENOMOTO_* を全部外し、本当の 1T・4T で回す。PYTHONPATH はこの作業木の python/。比べ先の highspy は台の 1.16.1。
# cargo test は push_checked で回す。
# 作業木の根から: [TS="1 4"] bash analysis/infeas_20261224/fuzz_hbc12.sh。ログは analysis/infeas_20261224/fuzz_hbc12_logs/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export PYTHONPATH="$PWD/python" OPENBLAS_NUM_THREADS=1
export ENOMOTO_MIP_HEURBAL=1 ENOMOTO_MIP_CUTINF=1 ENOMOTO_MIP_INFCHK_NOHEUR=1

L=${L:-analysis/infeas_20261224/fuzz_hbc12_logs}
mkdir -p $L
python3 -c "import highspy, importlib.metadata as m; print('HIGHSPY:', m.version('highspy'))"
run() { name=$1; shift; echo "== $name: $*"; env "$@" > $L/$name.log 2>&1; echo "rc=$?"; grep -E "^(HIGHSPY|bad|done|BAD|REFBAD|seed)" $L/$name.log | tail -6; }
for t in ${TS:-1 4}; do
  run tiny_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
  run highs_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
  run objint_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/objint_20261112/fuzz_objint.py 1000 0
  run objint2_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/objint_20261112/fuzz_objint.py 1000 5000
  run slack_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
  run domcol_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/pregd_20261128/fuzz_domcol.py 2000 0
  run eqlit_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/eqlit_20261209/fuzz_eqlit.py 300 0
  run fc_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_fixed_charge.py 300 0
  run bigbound_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_bigbound.py 300 0
  run bigm_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_bigm.py 300 0
  run sym1_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 200 0 1
  run sym2_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 300 0 2
  run rcbig_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/prelcg_20261206/fuzz_rcbig.py 500
  run rowcost_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 FUZZ_TL=60 FUZZ_ROWCOST=4 python3 scripts/mip_fuzz_symmetric.py 150 100 8
  run cutinf_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/infeas_20261224/fuzz_cutinf.py 1800 0
done
echo all-done
