#!/bin/bash
# ns1208400 の def と lm0 (ENOMOTO_MIP_LINMIR_TICK=0) を 1T・4T で 3 回ずつ交互に解く (300 秒、ENOMOTO_MIP_LOG=1 の標準エラーを残す)
D=$(dirname $0); M=$(python -c "import sys;sys.path.insert(0,'scripts');import run_miplib_benchmark as rb;from pathlib import Path;print(rb.fetch('ns1208400',Path('.miplib_cache')))")
export OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1
for t in 1 4; do for r in 1 2 3; do for a in def lm0; do
  f=$D/${a}_t${t}_r$r; [ -s $f.json ] && continue
  if [ $a = lm0 ]; then X="ENOMOTO_MIP_LINMIR_TICK=0"; else X=""; fi
  env $X ENOMOTO_MIP_THREADS=$t python scripts/run_miplib_benchmark.py --worker-ours $M --time-limit 300 --threads $t > $f.json 2> $f.err
  echo "$a t$t r$r $(cat $f.json)"
done; done; done
