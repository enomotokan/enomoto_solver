#!/bin/bash
# 既定の前処理の後の問題を書き出す: bash predump.sh 置き場 並列数 (1T、種 1、上限 60 秒。済みは飛ばす)
cd "$(dirname "$0")/../../.."; O=$1; mkdir -p $O; export O
one() { p=$1; [ -f $O/$p.mps ] && exit 0; OPENBLAS_NUM_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=$O/$p.part ENOMOTO_MIP_DEBUG_STOP_PRESOLVED=1 timeout 200 .venv/bin/python analysis/rel240g_20261228/worker.py ours $PWD/.miplib_cache/$p.mps 60 1 1e-4 > $O/$p.out 2> $O/$p.log
  if [ -f $O/$p.part ]; then mv $O/$p.part $O/$p.mps; else echo "なし $p rc $? $(tail -c 200 $O/$p.out)"; fi; }
export -f one; ls -S -r .miplib_cache/*.mps | xargs -n1 basename | sed 's/\.mps$//' | xargs -P $2 -I{} bash -c 'one {}'
echo 終わり
