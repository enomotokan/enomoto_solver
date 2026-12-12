#!/bin/bash
# 12 節 (腕 4 の直し方に「伝播 → Local-MIP」「伝播 → FJ」を足す、印 g) の誤答の確かめ。analysis/sublcg_20261211/fuzz.sh の写しで、
# ENOMOTO_* を全部外してから ENOMOTO_MIP_LCGPRIMAL (既定 rg) だけを付け、本当の 1T・4T で回す。8 節と同じく fuzz_objint の 2 本目・
# 対称の倍率 2・rcbig も足す。比べ先の highspy は台の 1.16.1。最後に cargo test を LCGPRIMAL を付けて回す。
# リポジトリの根から: bash analysis/lcgprimal_20261211/fuzz_g.sh [LCGPRIMAL の値]。ログは analysis/lcgprimal_20261211/fuzz_logs/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_LCGPRIMAL=${1:-rg}
L=${L:-analysis/lcgprimal_20261211/fuzz_logs/$ENOMOTO_MIP_LCGPRIMAL}
mkdir -p $L
python3 -c "import highspy, importlib.metadata as m; print('HIGHSPY:', m.version('highspy'))"
run() { name=$1; shift; echo "== $name: $*"; env "$@" > $L/$name.log 2>&1; echo "rc=$?"; grep -E "^(HIGHSPY|bad|done|BAD|REFBAD|seed)" $L/$name.log | tail -6; }
for t in 1 4; do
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
done
echo "== cargo test (LCGPRIMAL=$ENOMOTO_MIP_LCGPRIMAL)"
LD_LIBRARY_PATH=/usr/local/lib cargo test --release --config 'target.x86_64-unknown-linux-gnu.rustflags=["-C","link-arg=-L/usr/local/lib","-C","link-arg=-lpython3.13"]' > $L/cargo.log 2>&1
echo "rc=$?"; grep -E "^test result|FAILED" $L/cargo.log | head -5
echo all-done
