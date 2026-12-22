#!/bin/bash
# CLQTAB の既定化 (2026-12-21、利用者の承認) の誤答の確かめ (リポジトリの根から: bash analysis/clqtab_20261220/fuzz_def.sh)。analysis/slow240e_20261219/fuzz_def.sh の写しにクリークの fuzz を足したもの。analysis/wachplan_20261219/fuzz_def.sh の写し。元の説明:
# EXTRA の印のほかは
# ENOMOTO_* を全部外した既定で、本当の 1T・4T で回す。比べ先の highspy は台の 1.16.1 (/root/hs116 があれば前に置く)。
# cargo test は push_checked.sh で回す。ログは L (既定は analysis/clqtab_20261220/fuzz_logs_def/、コミットしない)。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
[ -d /root/hs116 ] && export PYTHONPATH=/root/hs116${PYTHONPATH:+:$PYTHONPATH}
L=${L:-analysis/clqtab_20261220/fuzz_logs_def}
mkdir -p $L
run() { name=$1; shift; echo "== $name: $* ${EXTRA:-}"; env ${EXTRA:-} "$@" > $L/$name.log 2>&1; echo "rc=$?"; grep -E "^(HIGHSPY|bad|done|BAD|REFBAD)" $L/$name.log | tail -6; }
for t in ${T:-1 4}; do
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
  run objrat_t$t ENOMOTO_MIP_THREADS=$t python3 analysis/slow_coll_20261219/fuzz_objrat.py 1000 0
  run clique_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_clique.py 500 0
  run clique2_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_clique.py 500 5000
  run objclq_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_objclq.py 500 0
  run binpack_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_binpack.py 300 0
  run components_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_components.py 200 0
done
echo all-done
