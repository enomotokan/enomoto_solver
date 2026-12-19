#!/bin/bash
# SYMKEEP=cx の手間を削った版の 64 問の測り直し (HEAD5 の依頼 3、2026-12-10)。手伝いの台で、リポジトリの根から:
#   bash analysis/symkfast_20261210/shard.sh <分担 0〜3>
# 版はブランチの先端 (72ff0d572 以降。fetch + merge の後に `pip install -e .`)。同時に 1 つ (ほかの計測・ビルドと重ねない)。
# 腕 (tags.json): def = 既定 (ORBGRP=m)、cx = SYMKEEP=cx。同じ (問題, 種) の 2 腕 × 1T・4T を続けて同じ台で回す。
# probs.txt (P58 ∪ 対称 32 問、64 問) × 種 1・2・3 を (問題, 種) の組で 4 つに分け、60 秒。
# 結果は analysis/symkfast_20261210/res_s<分担>.jsonl。run.py は同じ名前の行を飛ばすので、止まっても同じ呼び方で続きから回る。
set -u
cd "$(dirname "$0")/../.."
K=${1:?分担 0〜3}
N=4
export OUT=res_s$K.jsonl
mapfile -t P < analysis/symkfast_20261210/probs.txt
i=0; a=()
for p in "${P[@]}"; do for s in 1 2 3; do
  if [ $((i % N)) -eq "$K" ]; then for th in 1 4; do for t in def cx; do a+=("$p:$th:$s:$t"); done; done; fi
  i=$((i + 1))
done; done
TL=60 python3 analysis/symkfast_20261210/run.py "${a[@]}"
