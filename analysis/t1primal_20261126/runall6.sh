#!/bin/sh
# TREEEFF の g (前回の再スタートの得で木の中の再スタートを弱める試作、README 12 節) の P: sh runall6.sh K (K = 0〜2)。
# 1・4 スレッド × {既定, g} を同じビルドで。結果は res_P6_sK.jsonl。途中から再開できる。
cd "$(dirname "$0")"
python run.py "$1" shards_P6.json "res_P6_s$1.jsonl"
echo 全部済み
