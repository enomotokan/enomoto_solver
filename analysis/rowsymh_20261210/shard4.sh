#!/bin/bash
# ROWSYMH 文字 b の比べ (2026-12-14、g の既定化の後)。リポジトリの根から: bash analysis/rowsymh_20261210/shard4.sh <部> [分担 K] [N]
# 腕 (tags2.json): def = 既定 (g 入)、hg = h + g、bg = b + g (b は h を含む)。
# 部 a: 付いて動く列のある 3 問 (khb05250・neos-848589・savsched1、README 10 節)、def・hg・bg、1T・4T、種 1〜3、600 秒 → res7.jsonl (1 台で)。
# 部 p: primalset のうち前処理の後の G_row がある 28 問、def・bg、4T、種 1〜3、600 秒 → res8_s<K>.jsonl (N 台に分ける、既定 N=4)。
# 部 q: P58、def・bg、1T・4T、種 1〜3、60 秒 → res9_s<K>.jsonl (中立の確かめ)。
# 同じ (問題, 種) の腕は続けて同じ台で。run2.py は同じ名前の行を飛ばすので、止まっても同じ呼び方で続きから回る。
set -u
export OPENBLAS_NUM_THREADS=1
cd "$(dirname "$0")/../.."
D=analysis/rowsymh_20261210
PART=${1:?部 a・p・q}
K=${2:-0}
N=${3:-4}
a=()
case $PART in
a)
  for p in khb05250 neos-848589 savsched1; do for s in 1 2 3; do
    for t in def hg bg; do a+=("$p:1:$s:$t"); done
    for t in def hg bg; do a+=("$p:4:$s:$t"); done
  done; done
  OUT=res7.jsonl TL=600 python3 $D/run2.py "${a[@]}" ;;
p)
  i=0
  for p in academictimetablesmall app1-2 atlanta-ip bab2 brazil3 comp21-2idx cryptanalysiskb128n5obj16 gfd-schedulen180f7d50m30k18 highschool1-aigio irish-electricity map10 map16715-04 neos-1354092 neos-2746589-doon neos-3656078-kumeu neos-4532248-waihi neos-848589 ns1952667 nursesched-medium-hint03 physiciansched3-3 rail01 s100 savsched1 square41 square47 supportcase18 trento1 triptim1; do
    for s in 1 2 3; do
      if [ $((i % N)) -eq "$K" ]; then for t in def bg; do a+=("$p:4:$s:$t"); done; fi
      i=$((i + 1))
    done
  done
  OUT=res8_s$K.jsonl TL=600 python3 $D/run2.py "${a[@]}" ;;
q)
  mapfile -t P < $D/p58.txt
  i=0
  for p in "${P[@]}"; do
    for s in 1 2 3; do
      if [ $((i % N)) -eq "$K" ]; then
        for t in def bg; do a+=("$p:1:$s:$t"); done
        for t in def bg; do a+=("$p:4:$s:$t"); done
      fi
      i=$((i + 1))
    done
  done
  OUT=res9_s$K.jsonl TL=60 python3 $D/run2.py "${a[@]}" ;;
esac
