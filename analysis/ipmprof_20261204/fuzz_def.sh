#!/bin/bash
# 候補 5 (ENOMOTO_T_MF_STREAM・ENOMOTO_T_MF_POOL_GROW) を既定にした版の確かめ (環境変数なし = 新しい既定)。
# bash analysis/ipmprof_20261204/fuzz_def.sh → fuzz_def.out (ログは fuzz_logs/def_*、コミットしない)
set -u
D=$(cd "$(dirname "$0")" && pwd); L=$D/fuzz_logs; mkdir -p $L
cd "$D/../.."
python3 -c "import enomoto_solver as e; print(e.__file__)"
run() { name=$1; shift; echo "== $name: $*"; "$@" > $L/def_${name}.log 2>&1; echo "rc=$?"; tail -1 $L/def_${name}.log; }
for T in 1 4; do
  E="env ENOMOTO_MIP_THREADS=$T"
  run tiny_t$T $E ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
  run highs_t$T $E ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
  run objint_t$T $E python3 analysis/objint_20261112/fuzz_objint.py 1000 0
  run slack_t$T $E python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
  run tiny2_t$T $E ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 1000
  run objint2_t$T $E python3 analysis/objint_20261112/fuzz_objint.py 1000 5000
  run slack2_t$T $E python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 5000
done
# LP: 多前線法の下限を 0 にして、小さな問題でも多前線法 (新しい既定の形) を通す
run lp_mf env ENOMOTO_T_MF_MIN_FLOPS=0 python3 scripts/lp_fuzz_vs_highs.py 2000 ipm_crossover
run lp_auto env ENOMOTO_T_MF_MIN_FLOPS=0 python3 scripts/lp_fuzz_vs_highs.py 2000 auto
