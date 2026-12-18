#!/bin/bash
# 試作 ENOMOTO_MIP_TWIN の誤答の確かめ (リポジトリの根から: bash analysis/structheur_20261218/fuzz_twin.sh)。analysis/sublcg_20261211/fuzz.sh の写しで、
# ENOMOTO_* を全部外してから ENOMOTO_MIP_TWIN (既定 fr、TWIN=... で変えられる) だけを付け、1T・4T (TS で選べる) で回し、最後に cargo test。
# ログは analysis/structheur_20261218/fuzz_logs/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
[ -d /root/hs116 ] && export PYTHONPATH=/root/hs116${PYTHONPATH:+:$PYTHONPATH}
export ENOMOTO_MIP_TWIN=${TWIN:-fr}
# 回す並びは TS で変えられる (既定 "1 4"、例 TS=4)。
L=${L:-analysis/structheur_20261218/fuzz_logs}
mkdir -p $L
run() { name=$1; shift; echo "== $name: $*"; env "$@" > $L/$name.log 2>&1; echo "rc=$?"; grep -E "^(HIGHSPY|bad|done|BAD|REFBAD)" $L/$name.log | tail -6; true; }
for t in ${TS:-1 4}; do
  # 前段が動く大きさの問題 (既存の一式の問題では前段が一度も動かなかった)
  run sublcg_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 analysis/sublcg_20261211/fuzz_sublcg.py 1000 0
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
echo "== cargo test (TWIN)"
LD_LIBRARY_PATH=/usr/local/lib cargo test --release --config 'target.x86_64-unknown-linux-gnu.rustflags=["-C","link-arg=-L/usr/local/lib","-C","link-arg=-lpython3.13"]' > $L/cargo_twin.log 2>&1
echo "rc=$?"; grep -E "^test result|FAILED" $L/cargo_twin.log | head -3
echo all-done
