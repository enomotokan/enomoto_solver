#!/bin/bash
# nodesep 5.21: 先端 (作業木 /home/user/es_rc、892ce61ed) で、P58 の =1 の反転の数え (1T 種 1、60 秒) → 反転の起きた 7 本 + net12 (既定と fn) を =1・=2 × 種 1〜3 (1T、300 秒)。
# 1 回の起動は 6900 秒で止まる (台本は続きから回る)。
cd "$(dirname "$0")/../../.."
D=analysis/nodesep_20261222/rangechk
end=$(( $(date +%s) + 6900 ))
left() { echo $(( end - $(date +%s) )); }
timeout $(left) python3 $D/run_rc.py $D/jobs_tip_p58.json $D/res_tip_FMjE.jsonl /home/user/es_rc >> $D/run_tip_FMjE.out 2>&1 || exit $?
timeout $(left) python3 $D/run_rc.py $D/jobs_tip_moved.json $D/res_tip_FMjE.jsonl /home/user/es_rc >> $D/run_tip_FMjE.out 2>&1
