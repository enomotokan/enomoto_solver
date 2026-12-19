#!/bin/bash
# SYMKEEP=cx + ORBGRP=m の既定化の判断材料 (親 HEAD5 経由の利用者の依頼、2026-12-09)。手伝いの台で、リポジトリの根から:
#   bash analysis/symdef_20261209/shard.sh <分担 0〜3>
# 版はブランチの先端 (`git fetch` + `git merge` の後に `pip install -e .`)。同時に 1 つ (ほかの計測・ビルドと重ねない)。
# 腕 (tags.json): def = 既定、cxm = SYMKEEP=cx + ORBGRP=m、m = ORBGRP=m。同じ (問題, 種) の 3 腕 × 1T・4T は続けて同じ台で回す。
# 1) probs.txt (P58 ∪ 対称 32 問、64 問) × 種 1・2・3 を (問題, 種) の組で 4 つに分け、60 秒
# 2) noswot・ns1116954・mas74・mas76・ns1208400 × 種 1・2・3 を同じく分け、300 秒
# 結果は analysis/symdef_20261209/res_s<分担>.jsonl。run.py は同じ名前の行を飛ばすので、止まっても同じ呼び方で続きから回る。
set -u
cd "$(dirname "$0")/../.."
K=${1:?分担 0〜3}
N=4
export OUT=res_s$K.jsonl
mapfile -t P < analysis/symdef_20261209/probs.txt
i=0; a=()
for p in "${P[@]}"; do for s in 1 2 3; do
  if [ $((i % N)) -eq "$K" ]; then for th in 1 4; do for t in def cxm m; do a+=("$p:$th:$s:$t"); done; done; fi
  i=$((i + 1))
done; done
TL=60 python3 analysis/symdef_20261209/run.py "${a[@]}"
i=0; b=()
for p in noswot ns1116954 mas74 mas76 ns1208400; do for s in 1 2 3; do
  if [ $((i % N)) -eq "$K" ]; then for th in 1 4; do for t in def cxm m; do b+=("$p:$th:$s:$t"); done; done; fi
  i=$((i + 1))
done; done
TL=300 python3 analysis/symdef_20261209/run.py "${b[@]}"
