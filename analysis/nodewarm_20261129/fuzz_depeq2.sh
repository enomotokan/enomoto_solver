#!/bin/bash
# 試作 ENOMOTO_MIP_PRESOLVE_DEPEQ=1 (11 節の作り直し: 従属な等式を根・木の LP でだけ自由な行にする) を入れて、fuzz 7 本を
# 1 スレッドと 4 スレッドで回す。リポジトリの根から: PATH=.venv/bin:$PATH bash analysis/nodewarm_20261129/fuzz_depeq.sh。ログは analysis/nodewarm_20261129/fuzz_logs_depeq2/ (コミットしない)。
set -u
export ENOMOTO_MIP_PRESOLVE_DEPEQ=1
cd "$(dirname "$0")/../.."
L=analysis/nodewarm_20261129/fuzz_logs_depeq2; mkdir -p $L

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
unset ENOMOTO_MIP_THREADS
run lp_fuzz_simplex python3 scripts/lp_fuzz_vs_highs.py 2000 simplex
run lp_fuzz_auto python3 scripts/lp_fuzz_vs_highs.py 2000 auto
# LP の前処理の階数判定 (共通化で替えた経路) を通す
unset ENOMOTO_MIP_PRESOLVE_DEPEQ
run lp_fuzz_simplex_redeq0 env ENOMOTO_REDEQ_MODE=0 python3 scripts/lp_fuzz_vs_highs.py 2000 simplex
run lp_fuzz_simplex_redeq2 env ENOMOTO_REDEQ_MODE=2 python3 scripts/lp_fuzz_vs_highs.py 2000 simplex
