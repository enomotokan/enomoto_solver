#!/bin/bash
# k16x240b を 600 秒で、形ごとに 1 本ずつ順に回す (済んだものは飛ばす)。結果は k16_600.txt
cd "$(dirname "$0")"
C=/home/user/enomoto_solver/.miplib_cache
for th in 1 4; do for v in def a b ab; do
  key="t$th $v"; grep -q "^$key " k16_600.txt 2>/dev/null && continue
  [ $th = 1 ] && [ $v = def ] && continue   # 1T の既定は ../logs_hsslow/k16x240b.tip.err.gz (同じ src)
  e=""; [ $v != def ] && e="ENOMOTO_MIP_TREEROWS=$v"
  echo "$key $(python3 ../tsrun2.py /home/user/es_slow $C/k16x240b.mps $th 600 k16_600_t${th}_$v.err $e)" >> k16_600.txt
done; done
