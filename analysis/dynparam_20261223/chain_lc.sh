#!/bin/bash
# 試作 I の 1T: 半分・2 倍 (作業木 es_lc、版 5320f558d) を種 1 → 種 2 の順に回す (試作の腕 lcd は閉じたので回さない)。
# 1 回の起動は 6900 秒で止まる (台本は続きから回る)。
cd "$(dirname "$0")/../.."
D=analysis/dynparam_20261223
end=$(( $(date +%s) + 6900 ))
left() { echo $(( end - $(date +%s) )); }
for s in 1 2; do
  timeout $(left) python3 $D/run_lc.py $D/jobs_lc_hd_s$s.json $D/res_lc_hd_t1_FMjE.jsonl /home/user/es_lc >> $D/run_lc_hd_t1_FMjE.out 2>&1 || exit $?
done
