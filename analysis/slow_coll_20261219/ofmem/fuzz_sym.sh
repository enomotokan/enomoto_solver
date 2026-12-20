#!/bin/bash
# of_stab_memo の記憶の枠を既定にした形 (ENOMOTO_MIP_SYM_OF_MEMCAP 既定で入) の誤答の確かめ (2026-12-20、HEAD5 の依頼)。
# analysis/rlppearly_20261219/fuzz_def.sh の対称性の系統 (sym1・sym2・rowcost・symrestart) と sym_infeas・tiny を、ENOMOTO_* を全部外して 1T・4T で回す。
# リポジトリの根から: bash analysis/slow_coll_20261219/ofmem/fuzz_sym.sh。ログは analysis/slow_coll_20261219/ofmem/fuzz_logs/ (コミットしない)。
set -u
cd "$(dirname "$0")/../../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export PYTHONPATH="$PWD/python" OPENBLAS_NUM_THREADS=1
L=${L:-analysis/slow_coll_20261219/ofmem/fuzz_logs}
mkdir -p $L
python3 -c "import highspy, importlib.metadata as m; print('HIGHSPY:', m.version('highspy'))"
run() { name=$1; shift; echo "== $name: $*"; env "$@" > $L/$name.log 2>&1; echo "rc=$?"; grep -E "^(HIGHSPY|bad|done|BAD|REFBAD|seed)" $L/$name.log | tail -6; }
for t in 1 4; do
  run tiny_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
  run sym1_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 200 0 1
  run sym2_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 300 0 2
  run syminf_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_sym_infeas.py 300 0
  run rowcost_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 FUZZ_TL=60 FUZZ_ROWCOST=4 python3 scripts/mip_fuzz_symmetric.py 150 100 8
  echo "== symrestart_t$t (種ごと、1 問 300 秒の上限)"; bash analysis/rlppearly_20261219/symrestart_seeds.sh $t 200 300 > $L/symrestart_t$t.log 2>&1; tail -3 $L/symrestart_t$t.log
done
echo all-done
