#!/bin/bash
# fuzz_symrestart を種ごとに別のプロセスで、1 問 TO 秒 (既定 300) の上限つきで回す (1 問に上限がなく、試作の fuzz の一式が 1 時間止まったため)。
# 上限を越えた種は ENOMOTO_MIP_ROOTLPP_EARLY=0 (前の形) でも同じ上限で解き、ROOTLPP_EARLY のせいかを見る (12-19 の既定化の後も同じ)。
# リポジトリの根から: bash analysis/rlppearly_20261219/symrestart_seeds.sh <スレッド数> [種の数 200] [上限秒 300]
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export ENOMOTO_MIP_TCUTPROMO=${TCP:-1}  # TCUTPROMO の fuzz の写し (tcutpromo_20261220)
export PYTHONPATH="$PWD/python" OPENBLAS_NUM_THREADS=1
t=$1; N=${2:-200}; TO=${3:-300}; bad=0; slow=""
for s in $(seq 0 $((N - 1))); do
  out=$(ENOMOTO_MIP_ROOTLPP_EARLY=${SR_EARLY:-1} ENOMOTO_MIP_THREADS=$t timeout $TO python3 analysis/knowstore_20261208/fuzz_symrestart.py 1 $s 2>/dev/null); rc=$?
  if [ $rc -eq 124 ]; then
    t0=$(date +%s); ENOMOTO_MIP_ROOTLPP_EARLY=0 ENOMOTO_MIP_THREADS=$t timeout $TO python3 analysis/knowstore_20261208/fuzz_symrestart.py 1 $s > /dev/null 2>&1; rc0=$?
    echo "seed $s: ROOTLPP_EARLY 入は ${TO} 秒の上限を越えた。=0 (前の形) は rc=$rc0 ($(( $(date +%s) - t0 )) 秒)"; slow="$slow $s"; continue
  fi
  b=$(echo "$out" | grep -o '^bad [0-9]*' | awk '{print $2}')
  [ "${b:-x}" = 0 ] || { echo "seed $s: bad=${b:-?} rc=$rc"; echo "$out" | head -3; bad=$((bad + 1)); }
done
echo "symrestart t$t: 種 $N、bad $bad、上限越え [${slow# }]"
