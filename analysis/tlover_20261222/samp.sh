#!/bin/bash
# $1 = mps, $2 = 出力。10 秒ごとに gdb でスタックを採る
cd /
env OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_LOG=1 PYTHONPATH=/home/user/es_tl/python python3 /home/user/es_tl/scripts/run_miplib_benchmark.py --worker-ours $1 --time-limit 120 --threads 1 > $2.out 2> $2.err &
P=$!
sleep 3
for t in $(seq 1 25); do
  sleep 8
  kill -0 $P 2>/dev/null || break
  echo "=== t=$((3+8*t))" >> $2.stk
  gdb -p $P -batch -ex "thread apply all bt 25" 2>/dev/null | grep -E "^#" | grep -v "?? ()" | sed -E 's/0x[0-9a-f]+ in //' | cut -c1-220 >> $2.stk
done
wait $P
