#!/bin/bash
# nodesep 5.21: fnhc の入った版 (fe6615601、A' の最後の形) で、neos-911970 種 2〜5 × =1・=5・=5+A'、blend2・drayage-25-23・roll3000・supportcase26 種 2・3 × =1・=5 (1T、300 秒)。
cd "$(dirname "$0")/../../.."
D=analysis/nodesep_20261222/rangechk
timeout 6900 python3 $D/run_rc.py $D/jobs_a6.json $D/res_a6_FMjE.jsonl /home/user/es_a6 >> $D/run_a6_FMjE.out 2>&1
