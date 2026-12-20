#!/bin/bash
# bienst2 を 600 秒で、既定と TREEROWS=ab を 1T・4T・種 1・2 で 1 本ずつ順に回す (済んだものは飛ばす)。結果は bien_600.txt
cd "$(dirname "$0")"
C=/home/user/enomoto_solver/.miplib_cache
for th in 1 4; do for s in 1 2; do for v in def ab; do
  key="t$th s$s $v"; grep -q "^$key " bien_600.txt 2>/dev/null && continue
  e=""; [ $v != def ] && e="ENOMOTO_MIP_TREEROWS=$v"
  echo "$key $(SEED=$s python3 ../tsrun2.py /home/user/es_slow $C/bienst2.mps $th 600 bien_600_t${th}_s${s}_$v.err $e)" >> bien_600.txt
done; done; done
