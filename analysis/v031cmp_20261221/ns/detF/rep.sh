#!/bin/bash
# 使い方: rep.sh <名前> [追加の環境変数...]  es_tip で sp98ir 1T 種 1 を詳しいログで回す
cd /
name=$1; shift
env -i PATH=$PATH HOME=$HOME PYTHONPATH=/home/user/es_tip/python OPENBLAS_NUM_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_LOG=1 "$@" \
  python3 /home/user/enomoto_solver/scripts/run_miplib_benchmark.py --worker-ours /home/user/enomoto_solver/.miplib_cache/sp98ir.mps --time-limit 600 --threads 1 \
  > /tmp/claude-0/s/067691918300/scratchpad/det/$name.json 2> /tmp/claude-0/s/067691918300/scratchpad/det/$name.log
tail -1 /tmp/claude-0/s/067691918300/scratchpad/det/$name.json | cut -c1-200
