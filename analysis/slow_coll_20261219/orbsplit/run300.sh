#!/bin/bash
# ふるい (screen.jsonl) で B+A のオービトープが増えた 9 問を、既定と B+A で 1T 300 秒 (種 1) 解く。同時に 1 つだけ。
# リポジトリの根から: bash analysis/slow_coll_20261219/orbsplit/run300.sh。結果は res300.jsonl に 1 行ずつ足す (ログは logs300/、コミットしない)
cd "$(dirname "$0")"
W=$(cd ../../.. && pwd); C=${MIPLIB_CACHE:-$W/.miplib_cache}; mkdir -p logs300
for p in cvs08r139-94 cvs16r89-60 cvs16r106-72 neos-826650 neos-3045796-mogo neos-1223462 allcolor10 neos-1354092 neos-3759587-noosa; do
  for arm in def ba; do
    grep -q "\"problem\": \"$p\", \"arm\": \"$arm\"" res300.jsonl 2>/dev/null && continue
    ex=""; [ $arm = ba ] && ex="ENOMOTO_MIP_ORBGRP_LAZYK=1 ENOMOTO_MIP_ORBGRP_SPLIT=1"
    r=$(OPENBLAS_NUM_THREADS=1 python3 tsrun2.py $W $C/$p.mps 1 300 logs300/${p}_$arm.log $ex)
    of=$(grep -oE 'orbitopes [0-9]+: fixed [0-9]+ bounds, pruned [0-9]+ nodes' logs300/${p}_$arm.log | tail -1)
    echo "{\"problem\": \"$p\", \"arm\": \"$arm\", \"res\": $r, \"orbitope\": \"$of\"}" >> res300.jsonl
    echo "$p $arm $(echo $r | cut -c1-110) | $of"
  done
done
