#!/bin/bash
# prepass1 の試作の確かめ: H7if の 10 問 (roottime README 8 節) を、問題ごとに全部の腕で続けて回す。
# bash run10.sh [問題 ...]。結果は res_p.jsonl、ログは logs/<問題>_<腕>.log.gz
cd "$(dirname "$0")"
P=${@:-ex9 ex10 air03 neos8 qnet1 app1-1 air05 neos-860300 nursesched-sprint02 mc11}
for p in $P; do
  for a in ${ARMS:-base def leaf nbr all base_px prbext px_leaf px_nbr px_all}; do
    python3 p.py $a $p
  done
done
