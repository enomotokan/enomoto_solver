#!/bin/bash
# 前処理の試作 (prebreak2.md のクリーク行の拡張)の確かめ (tickleak.md)。リポジトリの根から: bash analysis/dynparam_20261223/prebreak2/verify.sh
# 入れた当方 (python/enomoto_solver の .so が 試作の版) で check_default と既定の fuzz 一式 (fuzzthreads_20261207/fuzz_default.sh) を 1T・4T。
cd "$(dirname "$0")/../../.."
export OPENBLAS_NUM_THREADS=1
D=analysis/dynparam_20261223/prebreak2
python3 analysis/protoscreen_20261124/check_default.py > $D/check_default.out 2>&1
for t in 1 4; do bash analysis/fuzzthreads_20261207/fuzz_default.sh $t > $D/fuzz_t$t.out 2>&1; done
echo done >> $D/fuzz_t4.out
