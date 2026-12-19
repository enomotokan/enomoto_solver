#!/bin/bash
# 試作 ENOMOTO_MIP_RESTORE_MAP=b + ENOMOTO_MIP_HL2_D2=r と ENOMOTO_MIP_NODECAP0=1 の誤答の確かめ。analysis/t1primal_20261126/fuzz_g.sh と同じ 7 本を
# 1 スレッドと 4 スレッドで回す。リポジトリの根から: PATH=.venv/bin:$PATH bash analysis/nodewarm_20261129/fuzz_rm.sh。ログは analysis/nodewarm_20261129/fuzz_logs/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
L=analysis/nodewarm_20261129/fuzz_logs; mkdir -p $L
export ENOMOTO_MIP_RESTORE_MAP=b ENOMOTO_MIP_HL2_D2=r ENOMOTO_MIP_NODECAP0=1
run() { name=$1; shift; echo "== $name: $*"; "$@" > $L/$name.log 2>&1; echo "rc=$?"; tail -4 $L/$name.log; }
for t in 1 4; do
  export ENOMOTO_MIP_THREADS=$t
  run fuzz_tiny_t$t env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
  run fuzz_highs_t$t env ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
  run fuzz_objint_t$t python3 analysis/objint_20261112/fuzz_objint.py 1000 0
  run fuzz_slack_t$t python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
  run fuzz_tiny2_t$t env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 1000
  run fuzz_objint2_t$t python3 analysis/objint_20261112/fuzz_objint.py 1000 5000
  run fuzz_slack2_t$t python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 5000
done
