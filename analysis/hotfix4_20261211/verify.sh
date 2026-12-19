#!/bin/bash
# HOTFIX4 の確かめ (リポジトリの根から: bash analysis/hotfix4_20261211/verify.sh)。ENOMOTO_* を外し、OPENBLAS_NUM_THREADS=1。
# 1. check_default (6 問、1T・種 1) を版 A・B で。2. 決定性: highsfix の 20 種 (fuzz_smallcoef) を 1T で A・B の版で解き、結果 (状態・目的値の repr) が同じか。
# 版は引数 (既定 before after。INCRAUDIT は C D)
set -u
cd "$(dirname "$0")/../.."
source .venv/bin/activate
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export OPENBLAS_NUM_THREADS=1
S=/tmp/claude-0/-home-user-enomoto-solver/bd5a46ac-8ff9-5b08-a008-d1cf7563b4a5/scratchpad
D=analysis/hotfix4_20261211
A=${1:-before}; B=${2:-after}
for v in $A $B; do
  echo "== check_default $v"
  PYTHONPATH=$S/inst-$v python3 analysis/protoscreen_20261124/check_default.py 2>&1 | tail -9
done
echo "== 決定性 (20 種、1T、$A と $B)"
for s in 28 61 127 218 287 306 358 400 780 1407 3 96 118 1463 852 5 50 500 1000 1999; do
  b=$(PYTHONPATH=$S/inst-$A:/root/hs116 ENOMOTO_MIP_THREADS=1 python3 analysis/highsfix_20261211/one.py $s 2>/dev/null | grep RESULT)
  a=$(PYTHONPATH=$S/inst-$B:/root/hs116 ENOMOTO_MIP_THREADS=1 python3 analysis/highsfix_20261211/one.py $s 2>/dev/null | grep RESULT)
  [ "$a" = "$b" ] && echo "$s same $a" || echo "$s DIFF before=$b after=$a"
done
echo verify-done
