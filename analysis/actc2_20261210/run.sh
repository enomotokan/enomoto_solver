#!/bin/bash
# LCGACT actc の確かめ直しの分担 K: bash analysis/actc2_20261210/run.sh K   (作業木の根で。2 時間の上限で止まったら同じコマンドで続きから)
# 腕 def・actc。結果は analysis/lcgtree_20261209/res_x<K>_{l4,p4,l1,p1}.jsonl (l = lcgproof 300 秒、p = P58 60 秒、数字はスレッド)。
set -e
K=$1
BUILD=1a203d3b0
git diff --quiet $BUILD -- src python Cargo.toml Cargo.lock pyproject.toml || { echo "src が BUILD=$BUILD と違う"; exit 1; }
get() { python -c "import json;print(','.join(p for s,p,t in json.load(open('analysis/actc2_20261210/shards.json'))['shards'][$K] if s=='$1' and t==$2))"; }
L4=$(get l 4); P4=$(get p 4); L1=$(get l 1); P1=$(get p 1)
[ -n "$L4" ] && python analysis/lcgtree_20261209/run.py x${K}_l4 4 1,2,3,4,5,6 300 def,actc $L4
[ -n "$P4" ] && python analysis/lcgtree_20261209/run.py x${K}_p4 4 1,2,3 60 def,actc $P4
[ -n "$L1" ] && python analysis/lcgtree_20261209/run.py x${K}_l1 1 1,2,3 300 def,actc $L1
[ -n "$P1" ] && python analysis/lcgtree_20261209/run.py x${K}_p1 1 1,2,3 60 def,actc $P1
echo "actc 確かめ直し 分担 $K 終わり"
