#!/bin/bash
# nodesep 5.21: A' (ENOMOTO_T_DUAL_TOL_NOISE=16) 単独と既定 (fnhc) の net12・rocI-4-11 × 種 1〜3 (1T、300 秒)。作業木 /home/user/es_a7 (3abd9ac77)。
cd "$(dirname "$0")/../../.."
D=analysis/nodesep_20261222/rangechk
timeout 6900 python3 $D/run_rc.py $D/jobs_a7.json $D/res_a7_FMjE.jsonl /home/user/es_a7 >> $D/run_a7_FMjE.out 2>&1
