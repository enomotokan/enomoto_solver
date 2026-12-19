#!/bin/bash
# ROWSYMH 段 3 (文字 g、支配のカット) の比べ (HEAD5 経由の利用者の判断、2026-12-11)。リポジトリの根から: bash analysis/rowsymh_20261210/shard3.sh <分担 0〜N-1> [N]
# 版はブランチの先端 (fetch + merge の後に組み直す)。同時に 1 つ (ほかの計測・ビルドと重ねない)。
# 腕 (tags2.json): def = 既定、g = ROWSYMH=g。
# 前半: 破れのあった 5 問 (misc07・neos-4738912-atrato・mcsched・uct-subprob・supportcase40)、1T・4T、種 1〜3、600 秒。
# 後半: P58 (p58.txt、analysis/lcggain_20261208/p58.json と同じ)、1T・4T、種 1〜3、60 秒 (中立の確かめ)。
# 同じ (問題, 種) の 1T・4T の 2 腕は、続けて同じ台で回す。(問題, 種) の組を N (既定 4) に分ける。
# 結果は analysis/rowsymh_20261210/res5_s<分担>.jsonl (600 秒) と res6_s<分担>.jsonl (60 秒)。run2.py は同じ名前の行を飛ばす。
set -u
# 計測の台本の numpy の OpenBLAS の待ちのスレッドがソルバーと芯を取り合わないように (HEAD5、2026-12-11)
export OPENBLAS_NUM_THREADS=1
cd "$(dirname "$0")/../.."
K=${1:?分担}
N=${2:-4}
D=analysis/rowsymh_20261210
i=0; a=()
for p in misc07 neos-4738912-atrato mcsched uct-subprob supportcase40; do
  for s in 1 2 3; do
    if [ $((i % N)) -eq "$K" ]; then
      for t in def g; do a+=("$p:1:$s:$t"); done
      for t in def g; do a+=("$p:4:$s:$t"); done
    fi
    i=$((i + 1))
  done
done
OUT=res5_s$K.jsonl TL=600 python3 $D/run2.py "${a[@]}"
mapfile -t P < $D/p58.txt
i=0; a=()
for p in "${P[@]}"; do
  for s in 1 2 3; do
    if [ $((i % N)) -eq "$K" ]; then
      for t in def g; do a+=("$p:1:$s:$t"); done
      for t in def g; do a+=("$p:4:$s:$t"); done
    fi
    i=$((i + 1))
  done
done
OUT=res6_s$K.jsonl TL=60 python3 $D/run2.py "${a[@]}"
