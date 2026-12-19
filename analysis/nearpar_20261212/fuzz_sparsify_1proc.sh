#!/bin/bash
# fuzz_sparsify を 1 問ずつ別のプロセスで回す (落ちも数える)。判定は fuzz_sparsify.py の judge (HiGHS 1e-9・SCIP)。
# リポジトリの根から: bash analysis/nearpar_20261212/fuzz_sparsify_1proc.sh 開始 終わり [THREADS]。出力は BAD・REFBAD・CRASH の行と最後の要約
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
a=$1; b=$2; t=${3:-1}
nb=0; nc=0; nt=0
for s in $(seq $a $b); do
  out=$(ENOMOTO_MIP_THREADS=$t OPENBLAS_NUM_THREADS=1 python3 analysis/proprow_20261212/fuzz_sparsify.py 1 $s 2>/dev/null)
  rc=$?
  if [ $rc -ne 0 ]; then echo "CRASH $s rc=$rc"; nc=$((nc+1)); continue; fi
  echo "$out" | grep -E "^(BAD|REFBAD)" && nb=$((nb+$(echo "$out" | grep -c "^BAD")))
  echo "$out" | grep -q "^TOLONLY" && nt=$((nt+1))
done
echo "seeds $a..$b threads $t: bad $nb crash $nc tolonly $nt"
