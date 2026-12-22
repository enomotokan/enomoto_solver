#!/bin/bash
# 使い方: vf.sh <名前> <負荷 0/1> [追加の環境変数...]  主のチェックアウトで sp98ir 1T 種 1
D=/tmp/claude-0/s/067691918300/scratchpad/det
name=$1; load=$2; shift 2
pids=""
if [ "$load" = 1 ]; then for i in 1 2 3; do python3 -c "while True: pass" & pids="$pids $!"; done; fi
cd /
env -i PATH=$PATH HOME=$HOME PYTHONPATH=/home/user/enomoto_solver/python OPENBLAS_NUM_THREADS=1 ENOMOTO_T_MIP_SEED=1 "$@" \
  python3 /home/user/enomoto_solver/scripts/run_miplib_benchmark.py --worker-ours /home/user/enomoto_solver/.miplib_cache/sp98ir.mps --time-limit 600 --threads 1 \
  > $D/$name.json 2> $D/$name.log
[ -n "$pids" ] && kill $pids
echo "$name $(tail -1 $D/$name.json | python3 -c 'import json,sys; r=json.loads(sys.stdin.read()); print(r["status"], r["nodes"], round(r["time"],1))')"
