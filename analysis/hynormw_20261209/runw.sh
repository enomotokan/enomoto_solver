#!/bin/bash
# HYNORM の広げた計測の分担 K: bash analysis/hynormw_20261209/runw.sh K   (作業木の根で。2 時間の上限で止まったら同じコマンドで続きから)
# 1T (種 1〜3) を回してから 4T (種 1〜3)。結果は analysis/lcgtree_20261209/res_w<K>_t1.jsonl・res_w<K>_t4.jsonl。
set -e
K=$1
BUILD=2ca459bcc
git diff --quiet $BUILD -- src python Cargo.toml Cargo.lock pyproject.toml || { echo "src が BUILD=$BUILD と違う"; exit 1; }
P=$(python -c "import json;print(','.join(json.load(open('analysis/hynormw_20261209/shards.json'))['shards'][$K]))")
python analysis/lcgtree_20261209/run.py w${K}_t1 1 1,2,3 120 def,norm $P
python analysis/lcgtree_20261209/run.py w${K}_t4 4 1,2,3 120 def,norm $P
echo "分担 $K 終わり"
