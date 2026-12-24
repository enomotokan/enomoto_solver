#!/bin/bash
# ビルドの後に、数えの一巡 (4 本並列、秒は比べない) を回す
cd "$(dirname "$0")"
while pgrep -x rustc >/dev/null || pgrep -f build_checked >/dev/null; do sleep 3; done
for k in 0 1 2 3; do python3 run_op.py jobs_cnt_$k.json res_cnt_$k.jsonl > /dev/null & sleep 1; done; wait
