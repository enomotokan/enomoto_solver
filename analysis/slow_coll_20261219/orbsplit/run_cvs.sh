#!/bin/bash
# cvs の 3 問で B+A の界の悪化が運かを見る: 腕 (既定 def・B+A ba・B だけ b・A だけ a・B+A+1b bab・B+A+分枝の前の試し bap) × 種、1T 300 秒。同時に 1 つだけ。
# リポジトリの根から: CVS_PROBS="..." CVS_ARMS="def ba" CVS_SEEDS="2 3" bash analysis/slow_coll_20261219/orbsplit/run_cvs.sh
# 結果は res_cvs.jsonl に 1 行ずつ足す (済んだ組は飛ばす)。ログは logs_cvs/ (コミットしない)
cd "$(dirname "$0")"
W=$(cd ../../.. && pwd); C=${MIPLIB_CACHE:-$W/.miplib_cache}; mkdir -p logs_cvs
for p in ${CVS_PROBS:-cvs08r139-94 cvs16r89-60 cvs16r106-72}; do
  for sd in ${CVS_SEEDS:-2 3}; do
    for arm in ${CVS_ARMS:-def ba}; do
      grep -q "\"problem\": \"$p\", \"arm\": \"$arm\", \"seed\": $sd" res_cvs.jsonl 2>/dev/null && continue
      case $arm in
        def) ex="";;
        ba) ex="ENOMOTO_MIP_ORBGRP_LAZYK=1 ENOMOTO_MIP_ORBGRP_SPLIT=1";;
        b) ex="ENOMOTO_MIP_ORBGRP_LAZYK=1";;
        a) ex="ENOMOTO_MIP_ORBGRP_SPLIT=1";;
        bap) ex="ENOMOTO_MIP_ORBGRP_LAZYK=1 ENOMOTO_MIP_ORBGRP_SPLIT=1 ENOMOTO_MIP_ORBITOPE_PREBRANCH=1";;
        bab) ex="ENOMOTO_MIP_ORBGRP_LAZYK=1 ENOMOTO_MIP_ORBGRP_SPLIT=1 ENOMOTO_MIP_ORBITOPE_BRANCH_ALL=1";;
      esac
      r=$(SEED=$sd OPENBLAS_NUM_THREADS=1 python3 tsrun2.py $W $C/$p.mps 1 300 logs_cvs/${p}_${arm}_s$sd.log $ex)
      of=$(grep -oE 'orbitopes [0-9]+: fixed [0-9]+ bounds, pruned [0-9]+ nodes' logs_cvs/${p}_${arm}_s$sd.log | tail -1)
      echo "{\"problem\": \"$p\", \"arm\": \"$arm\", \"seed\": $sd, \"res\": $r, \"orbitope\": \"$of\"}" >> res_cvs.jsonl
      echo "$p $arm s$sd $(echo $r | cut -c1-110) | $of"
    done
  done
done
