#!/bin/bash
# LCGACT の 4T の計測の分担 K: bash analysis/hynormw_20261209/runa.sh K   (作業木の根で。2 時間の上限で止まったら同じコマンドで続きから)
# 結果は analysis/lcgtree_20261209/res_a<K>_p.jsonl (P58、60 秒)・res_a<K>_l.jsonl (lcgproof、300 秒)。
set -e
K=$1
BUILD=2ca459bcc
git diff --quiet $BUILD -- src python Cargo.toml Cargo.lock pyproject.toml || { echo "src が BUILD=$BUILD と違う"; exit 1; }
get() { python -c "import json;print(','.join(p for s,p in json.load(open('analysis/hynormw_20261209/shards_act.json'))['shards'][$K] if s=='$1'))"; }
PP=$(get p); PL=$(get l)
[ -n "$PP" ] && python analysis/lcgtree_20261209/run.py a${K}_p 4 1,2 60 def,actc,act $PP
[ -n "$PL" ] && python analysis/lcgtree_20261209/run.py a${K}_l 4 1,2 300 def,actc,act $PL
echo "LCGACT 分担 $K 終わり"
