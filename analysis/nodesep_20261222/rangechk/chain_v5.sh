#!/bin/bash
# nodesep 5.21: =5 の 1T。作業木 /home/user/es_v5 (d21e26d4a)。P58 61 問 × =1・=5 × 種 1 (60 秒) → 反転の起きた 7 本 + net12 (既定・fn) × =1・=5 × 種 1〜3 (300 秒)。
# 1 回の起動は 6900 秒で止まる (台本は続きから回る)。
cd "$(dirname "$0")/../../.."
D=analysis/nodesep_20261222/rangechk
end=$(( $(date +%s) + 6900 ))
left() { echo $(( end - $(date +%s) )); }
timeout $(left) python3 $D/run_rc.py $D/jobs_v5_p58.json $D/res_v5_FMjE.jsonl /home/user/es_v5 >> $D/run_v5_FMjE.out 2>&1 || exit $?
timeout $(left) python3 $D/run_rc.py $D/jobs_v5_moved.json $D/res_v5_FMjE.jsonl /home/user/es_v5 >> $D/run_v5_FMjE.out 2>&1
