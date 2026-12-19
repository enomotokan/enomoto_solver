#!/bin/bash
# ROWSYMH 段 2 の比べ (HEAD5 経由の利用者の承認、2026-12-10)。リポジトリの根から: bash analysis/rowsymh_20261210/shard2.sh <分担 0〜3>
# 版はブランチの先端 (fetch + merge の後に組み直す)。同時に 1 つ (ほかの計測・ビルドと重ねない)。60 秒。
# 腕 (tags2.json): def = 既定、cx = SYMKEEP=cx、h = ROWSYMH=h (新しい暫定解ごとの入れ替え、1T・4T 共通)、cxh = cx + h、
#   f = ROWSYMH=f (h に加えて 4T の根の FJ・LM の中で入れ替えた解を次の始点に。4T だけ)。
# 問題: probs64.txt (P58 ∪ 対称 32 問)。G_row が G より大きい 16 問 (spread16.txt、揺れの計測) は種 1〜8、ほかは種 1〜3。
# 同じ (問題, 種) の 1T の 4 腕と 4T の 5 腕は、続けて同じ台で回す。(問題, 種) の組を 4 つに分ける。
# 結果は analysis/rowsymh_20261210/res2_s<分担>.jsonl。run2.py は同じ名前の行を飛ばすので、止まっても同じ呼び方で続きから回る。
set -u
cd "$(dirname "$0")/../.."
K=${1:?分担 0〜3}
N=4
D=analysis/rowsymh_20261210
export OUT=res2_s$K.jsonl
mapfile -t P < $D/probs64.txt
mapfile -t S < $D/spread16.txt
i=0; a=()
for p in "${P[@]}"; do
  ns=3; for q in "${S[@]}"; do [ "$q" = "$p" ] && ns=8; done
  for s in $(seq 1 $ns); do
    if [ $((i % N)) -eq "$K" ]; then
      for t in def cx h cxh; do a+=("$p:1:$s:$t"); done
      for t in def cx h cxh f; do a+=("$p:4:$s:$t"); done
    fi
    i=$((i + 1))
  done
done
TL=60 python3 $D/run2.py "${a[@]}"
