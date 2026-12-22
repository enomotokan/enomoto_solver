#!/bin/bash
# gapsplit 4.4 節の 5 問のノードの LP の内訳 (既定 + 計数 ENOMOTO_MIP_NODELP_DIAG、1T・種 1・600 秒)。済んだものは飛ばす。結果は node5.jsonl
cd "$(dirname "$0")/../.."
GD=$(git rev-parse --git-dir); printf "pid %s\nwhat lpiter node5\n" $$ > "$GD/measuring"
export OPENBLAS_NUM_THREADS=1 RUN1_THREADS=1 RUN1_SEED=1
for p in traininstance6 neos-2978193-inde neos-2746589-doon satellites2-60-fs netdiversion; do
  grep -q "\"$p\"" analysis/lpiter_20261222/node5.jsonl 2>/dev/null && continue
  python3 analysis/lpiter_20261222/run1.py analysis/lpiter_20261222/node5.jsonl diag $p 600 1
done
rm -f "$GD/measuring"
echo node5-done
