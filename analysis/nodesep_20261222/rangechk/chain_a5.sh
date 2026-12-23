#!/bin/bash
# nodesep 5.21: P58 61 問 × =1・=5・=5 + 案 A' (ENOMOTO_T_DUAL_TOL_NOISE=16) × 種 1 (1T、60 秒)。作業木 /home/user/es_a5 (fba57dfc5、fnhc の既定化 9303df0aa6 と A' を含む)。
# 1 回の起動は 6900 秒で止まる (台本は続きから回る)。
cd "$(dirname "$0")/../../.."
D=analysis/nodesep_20261222/rangechk
timeout 6900 python3 $D/run_rc.py $D/jobs_a5_p58.json $D/res_a5_FMjE.jsonl /home/user/es_a5 >> $D/run_a5_FMjE.out 2>&1
