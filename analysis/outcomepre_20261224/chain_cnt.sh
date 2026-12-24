#!/bin/bash
# 走っているビルドの後に、cargo test つきの push、合流後の版のビルド、数えの一巡 (4 本並列、秒は比べない) を順に回す。
# push かビルドに失敗したら、そこで止める
set -o pipefail
cd "$(dirname "$0")/../.."
while pgrep -x rustc >/dev/null || pgrep -f scripts/build_checked.sh >/dev/null; do sleep 3; done
bash scripts/push_checked.sh ccr-1beed81b-ex0uhq 2>&1 | tail -15 || exit 1
cargo build --release 2>&1 | tail -1 || exit 1
pip install -q -e . 2>&1 | grep -v "^WARNING" | tail -1
cd analysis/outcomepre_20261224
for k in 0 1 2 3; do python3 run_op.py jobs_cnt_$k.json res_cnt_$k.jsonl > /dev/null & sleep 1; done; wait
