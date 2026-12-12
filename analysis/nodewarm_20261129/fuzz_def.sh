#!/bin/bash
# 新しい既定 (RESTORE_MAP=b + HL2_D2=r を既定にした版) の誤答の確かめ。fuzz_rm.sh と同じ 7 本を環境変数なしで
# 1 スレッドと 4 スレッドで回す。リポジトリの根から: PATH=.venv/bin:$PATH bash analysis/nodewarm_20261129/fuzz_def.sh。ログは analysis/nodewarm_20261129/fuzz_logs_def/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
L=analysis/nodewarm_20261129/fuzz_logs_def; mkdir -p $L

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
