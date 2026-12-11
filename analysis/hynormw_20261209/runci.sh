#!/bin/bash
# HYNORM=ci (normci) の広げた計測の分担 K: bash analysis/hynormw_20261209/runci.sh K   (作業木の根で。2 時間の上限で止まったら同じコマンドで続きから)
# 問題の分け方は runw.sh と同じ shards.json。前回の BUILD 2ca459bcc の後に既定の道筋を変える変更 (ORBGRP の既定 m) が入ったので def も回し直す。
# 1T (種 1〜3) を回してから 4T (種 1〜3)。結果は analysis/lcgtree_20261209/res_ci<K>_t1.jsonl・res_ci<K>_t4.jsonl。
set -e
K=$1
BUILD=6c7a4fddf
git diff --quiet $BUILD -- src python Cargo.toml Cargo.lock pyproject.toml || { echo "src が BUILD=$BUILD と違う"; exit 1; }
P=$(python -c "import json;print(','.join(json.load(open('analysis/hynormw_20261209/shards.json'))['shards'][$K]))")
python analysis/lcgtree_20261209/run.py ci${K}_t1 1 1,2,3 120 def,normci $P
python analysis/lcgtree_20261209/run.py ci${K}_t4 4 1,2,3 120 def,normci $P
echo "分担 $K 終わり"
