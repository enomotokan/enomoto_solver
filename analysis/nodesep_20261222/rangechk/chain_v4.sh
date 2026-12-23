#!/bin/bash
# nodesep 5.21: =4 (案 a) の 1T。作業木 /home/user/es_v4 (06047d1b7)。反転の起きた 7 本 + net12 (既定・fn) × =1・=4 × 種 1〜3 (300 秒) → P58 61 問 × =1・=4 × 種 1 (60 秒)。
# 1 回の起動は 6900 秒で止まる (台本は続きから回る)。
cd "$(dirname "$0")/../../.."
D=analysis/nodesep_20261222/rangechk
end=$(( $(date +%s) + 6900 ))
left() { echo $(( end - $(date +%s) )); }
timeout $(left) python3 $D/run_rc.py $D/jobs_v4_moved.json $D/res_v4_FMjE.jsonl /home/user/es_v4 >> $D/run_v4_FMjE.out 2>&1 || exit $?
timeout $(left) python3 $D/run_rc.py $D/jobs_v4_p58.json $D/res_v4_FMjE.jsonl /home/user/es_v4 >> $D/run_v4_FMjE.out 2>&1
