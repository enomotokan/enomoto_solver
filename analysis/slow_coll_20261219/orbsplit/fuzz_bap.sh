#!/bin/bash
# 試作 B+A+分枝の前の試し (ENOMOTO_MIP_ORBGRP_LAZYK=1・ENOMOTO_MIP_ORBGRP_SPLIT=1・ENOMOTO_MIP_ORBITOPE_PREBRANCH=1) の誤答の確かめ (2026-12-20、HEAD5 の依頼)。
# analysis/rlppearly_20261219/fuzz_def.sh の対称性の系統 (sym1・sym2・rowcost・symrestart) と sym_infeas・tiny を、ENOMOTO_* を全部外して 1T・4T で回す。
# リポジトリの根から: bash analysis/slow_coll_20261219/orbsplit/fuzz_bap.sh。ログは analysis/slow_coll_20261219/orbsplit/fuzz_logs_bap/ (コミットしない)。
set -u
cd "$(dirname "$0")/../../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export PYTHONPATH="$PWD/python" OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_ORBGRP_LAZYK=1 ENOMOTO_MIP_ORBGRP_SPLIT=1 ENOMOTO_MIP_ORBITOPE_PREBRANCH=1
L=${L:-analysis/slow_coll_20261219/orbsplit/fuzz_logs_bap}
mkdir -p $L
python3 -c "import highspy, importlib.metadata as m; print('HIGHSPY:', m.version('highspy'))"
run() { name=$1; shift; echo "== $name: $*"; env "$@" > $L/$name.log 2>&1; echo "rc=$?"; grep -E "^(HIGHSPY|bad|done|BAD|REFBAD|seed)" $L/$name.log | tail -6; }
for t in 1 4; do
  run highs_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
  run tiny_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
  run sym1_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 200 0 1
  run sym2_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 300 0 2
  run syminf_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_sym_infeas.py 300 0
  run rowcost_t$t ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 FUZZ_TL=60 FUZZ_ROWCOST=4 python3 scripts/mip_fuzz_symmetric.py 150 100 8
  # symrestart_seeds.sh は ENOMOTO_* を外すので、同じ回し方 (種ごと 300 秒の上限) をここで B+A を入れて回す
  echo "== symrestart_t$t (種ごと、1 問 300 秒の上限)"; bad=0; over=""
  for s in $(seq 0 199); do out=$(ENOMOTO_MIP_THREADS=$t timeout 300 python3 analysis/knowstore_20261208/fuzz_symrestart.py 1 $s 2>/dev/null); rc=$?
    if [ $rc = 124 ]; then over="$over $s"; elif ! echo "$out" | grep -q '^bad 0'; then bad=$((bad+1)); echo "seed $s: $out" >> $L/symrestart_t$t.log; fi; done
  echo "symrestart t$t: 種 200、bad $bad、上限越え [$over ]" | tee -a $L/symrestart_t$t.log
done
echo all-done
