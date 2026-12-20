#!/bin/bash
# ../fuzz_objrat_def.sh の写しで、OBJRAT の代わりに試作 ENOMOTO_MIP_TREEROWS=ab を入れ、TREEROWS 入りのビルド (d438b7883、ES_PY) で回すもの (2026-12-20)。その元: analysis/rowsymh_20261210/fuzz_def.sh。元の説明: ROWSYMH の g を既定にした形 (def) の誤答の確かめ (2026-12-14、利用者の決定)。analysis/vblift_20261214/fuzz.sh の写しで、
# ENOMOTO_* を全部外し (g は既定で入)、本当の 1T・4T で回す。比べ先の highspy は台の 1.16.1。
# cargo test は push_checked で回す。
# リポジトリの根から: bash analysis/rowsymh_20261210/fuzz_def.sh。ログは analysis/rowsymh_20261210/fuzz_logs/def/ (コミットしない)。
set -u
cd "$(dirname "$0")/../../.."
export PYTHONPATH=${ES_PY:-/home/user/es_slow/python}
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
# 試作 ENOMOTO_MIP_TREEROWS=${TR:-ab} を入れて回す (k16x240b.md 6 節。abc は TR=abc)
export ENOMOTO_MIP_TREEROWS=${TR:-ab}
# 目的だけ崩す対称性のファズ (g のカットが出る形、9.4 節) も足す
L=${L:-analysis/rowsymh_20261210/fuzz_logs/treerows_${TR:-ab}}
mkdir -p $L
python3 -c "import highspy, importlib.metadata as m; print('HIGHSPY:', m.version('highspy'))"
run() { name=$1; shift; grep -qE "^(bad|done) " $L/$name.log 2>/dev/null && { echo "== $name: 済み"; grep -E "^(bad|done) " $L/$name.log | tail -1; return; }; echo "== $name: $*"; env "$@" > $L/$name.log 2>&1; echo "rc=$?"; grep -E "^(HIGHSPY|bad|done|BAD|REFBAD|seed)" $L/$name.log | tail -6; }
for t in ${T:-1 4}; do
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
  run symrestart_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/knowstore_20261208/fuzz_symrestart.py 200 0
  run rowcost_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 FUZZ_TL=60 FUZZ_ROWCOST=4 python3 scripts/mip_fuzz_symmetric.py 150 100 8
done
echo all-done
