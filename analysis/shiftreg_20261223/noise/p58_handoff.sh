#!/bin/bash
# P58 の 1T 種 1 を 60 秒ずつ解き、双対単体法の仕上げから主単体法への引き継ぎの回数・時間 (`MIP: HANDOFF` の行) を数える (案 A' の木の当たり)。
# リポジトリの根から: bash analysis/shiftreg_20261223/noise/p58_handoff.sh <腕の名前> [ENOMOTO_…=値 ...]
# 出力: analysis/shiftreg_20261223/noise/p58_handoff_<腕>.tsv (問題・状態・目的値・ノード・秒・HANDOFF の行)。ログ (slowrest/logs/p58h_<腕>_<問題>.log) は数えた後に消す
set -u
cd "$(dirname "$0")/../../.."
arm=$1; shift
out=analysis/shiftreg_20261223/noise/p58_handoff_$arm.tsv; : > $out
for p in $(cat analysis/rowsymh_20261210/p58.txt); do
  r=$(LOGRUN_TL=${TL:-60} python3 analysis/v031cmp_20261221/slowrest/logrun.py p58h_${arm}_$p main $p 1 1 "$@" | tail -1)
  h=$(grep "MIP: HANDOFF" analysis/v031cmp_20261221/slowrest/logs/p58h_${arm}_$p.log | tail -1)
  printf "%s\t%s\t%s\n" "$p" "$r" "$h" >> $out
  rm -f analysis/v031cmp_20261221/slowrest/logs/p58h_${arm}_$p.log
done
