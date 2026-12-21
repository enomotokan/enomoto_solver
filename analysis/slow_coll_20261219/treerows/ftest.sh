#!/bin/bash
# TREEROWS の f (外しては戻される行を残す) の試し: 作業木 /home/user/es_slow (d2e8ba371d + f) で、abc と abcf を 600 秒で比べる。済んだものは飛ばす。結果は ftest.txt、ログは ftest/
cd "$(dirname "$0")"
C=/home/user/enomoto_solver/.miplib_cache
GD=$(git rev-parse --git-dir); printf "pid %s\nwhat slow_coll treerows ftest\n" $$ > "$GD/measuring"
mkdir -p ftest
one() { f=$1; th=$2; s=$3; v=$4; key="$f t$th s$s $v"; grep -q "^$key " ftest.txt 2>/dev/null && return
  echo "$key $(SEED=$s python3 ../tsrun2.py /home/user/es_slow $C/$f.mps $th 600 ftest/${f}_t${th}_s${s}_$v.err ENOMOTO_MIP_TREEROWS=$v)" >> ftest.txt; gzip -f ftest/${f}_t${th}_s${s}_$v.err; }
for v in abcf abc; do one neos-911970 1 1 $v; done
one k16x240b 1 1 abcf
for s in 2 3; do one neos-911970 1 $s abcf; done
for s in 1 2; do one bienst2 1 $s abcf; done
one k16x240b 4 1 abcf
rm -f "$GD/measuring"
echo ftest-done
