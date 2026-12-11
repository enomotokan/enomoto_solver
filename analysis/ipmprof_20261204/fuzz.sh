#!/bin/bash
# 候補 1・2・5 (ENOMOTO_XO_PUSH_FINISH・ENOMOTO_XO_PUSH_RACE・ENOMOTO_T_MF_STREAM) の誤答の確かめ。pip install -e . した版で回す。
# bash analysis/ipmprof_20261204/fuzz.sh   → analysis/ipmprof_20261204/fuzz.out (ログは fuzz_logs/、コミットしない)
#  - MIP の fuzz 7 本 (analysis/rootrace_20261204/fuzz.sh と同じ組) を、3 つとも立てて 1T・4T で。
#  - LP の fuzz (scripts/lp_fuzz_vs_highs.py、lp_solver=ipm_crossover) を、それぞれの道を必ず通す設定で:
#    stream: ENOMOTO_T_MF_STREAM=1 (多前線法を使う大きさは fuzz の問題では少ないので、MF の下限を 0 にする)
#    race:   ENOMOTO_XO_PUSH_RACE=1、小さな問題も 1 スレッドのプールにしない (ENOMOTO_T_XO_SERIAL_NNZ=0) ので、押し出しがあれば同時実行に入る
#    finish: ENOMOTO_XO_PUSH_FINISH=1、押し出しの上限をほぼ 0 (ENOMOTO_T_XO_MEGIDDO_TIME_FACTOR=1e-12) にし、諦める本数を 1 にして
#            時間切れの道を必ず通す (既定の形なら全部諦めて二段解法になる所を、境界に寄せた基底から仕上げる)
set -u
D=$(cd "$(dirname "$0")" && pwd); L=$D/fuzz_logs; mkdir -p $L
cd "$D/../.."
python3 -c "import enomoto_solver as e; print(e.__file__)"
run() { name=$1; shift; echo "== $name: $*"; "$@" > $L/${name}.log 2>&1; echo "rc=$?"; tail -2 $L/${name}.log; }
ALL="ENOMOTO_XO_PUSH_FINISH=1 ENOMOTO_XO_PUSH_RACE=1 ENOMOTO_T_MF_STREAM=1"
for T in 1 4; do
  E="env $ALL ENOMOTO_MIP_THREADS=$T"
  run tiny_t$T $E ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
  run highs_t$T $E ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
  run objint_t$T $E python3 analysis/objint_20261112/fuzz_objint.py 1000 0
  run slack_t$T $E python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
  run tiny2_t$T $E ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 1000
  run objint2_t$T $E python3 analysis/objint_20261112/fuzz_objint.py 1000 5000
  run slack2_t$T $E python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 5000
done
run lp_base env python3 scripts/lp_fuzz_vs_highs.py 2000 ipm_crossover
run lp_stream env ENOMOTO_T_MF_STREAM=1 ENOMOTO_T_MF_MIN_FLOPS=0 python3 scripts/lp_fuzz_vs_highs.py 2000 ipm_crossover
run lp_race env ENOMOTO_XO_PUSH_RACE=1 ENOMOTO_T_XO_SERIAL_NNZ=0 python3 scripts/lp_fuzz_vs_highs.py 2000 ipm_crossover
run lp_finish env ENOMOTO_XO_PUSH_FINISH=1 ENOMOTO_T_XO_MEGIDDO_TIME_FACTOR=1e-12 ENOMOTO_T_XO_MEGIDDO_GIVEUP=1 python3 scripts/lp_fuzz_vs_highs.py 2000 ipm_crossover
run lp_all env $ALL ENOMOTO_T_MF_MIN_FLOPS=0 ENOMOTO_T_XO_SERIAL_NNZ=0 ENOMOTO_T_XO_MEGIDDO_TIME_FACTOR=1e-12 ENOMOTO_T_XO_MEGIDDO_GIVEUP=1 python3 scripts/lp_fuzz_vs_highs.py 2000 ipm_crossover
