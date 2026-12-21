#!/bin/bash
# TREEROWS の g (a を入れる区間と切る区間を交互に置いて効きで選ぶ) の試し: 主の作業木 (6a205bb885、g 入り) で abcg を 600 秒で比べる。済んだものは飛ばす。結果は gtest.txt、ログは gtest/
cd "$(dirname "$0")"
C=/home/user/enomoto_solver/.miplib_cache
GD=$(git rev-parse --git-dir); printf "pid %s\nwhat slow_coll treerows gtest\n" $$ > "$GD/measuring"
mkdir -p gtest
one() { f=$1; th=$2; s=$3; v=$4; key="$f t$th s$s $v"; grep -q "^$key " gtest.txt 2>/dev/null && return
  echo "$key $(SEED=$s python3 ../tsrun2.py /home/user/enomoto_solver $C/$f.mps $th 600 gtest/${f}_t${th}_s${s}_$v.err ENOMOTO_MIP_TREEROWS=$v)" >> gtest.txt; gzip -f gtest/${f}_t${th}_s${s}_$v.err; }
one neos-911970 1 1 abcg
one k16x240b 1 1 abcg
for s in 2 3; do one neos-911970 1 $s abcg; done
one k16x240b 4 1 abcg
for s in 1 2; do one bienst2 1 $s abcg; done
rm -f "$GD/measuring"
echo gtest-done
