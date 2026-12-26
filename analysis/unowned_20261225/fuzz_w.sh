#!/bin/bash
# 渡した数などはプロセスの累計の行の最後の値。
# POLISH_KEEP=w の fuzz (HiGHS 1.16.1 との突き合わせ)。bash fuzz_w.sh <作業木>。c = 冷たく解く手間の倍率 (0.05 は止める動作を踏ませる)
W=$1; cd / ; export PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_POLISH_KEEP=w ENOMOTO_MIP_LOG=1
for th in 1 4; do for c in 1 0.05; do for x in "vs_highs 1500" "fixed_charge 500" "genlazy 300" "implint 1000"; do
  set -- $x
  E=$(mktemp)
  R=$(ENOMOTO_MIP_THREADS=$th ENOMOTO_T_MIP_POLISH_RACE_C=$c timeout 1500 python3 $W/scripts/mip_fuzz_$1.py $2 700000 2> >(grep -a "POLISH_KEEP: given" > $E) | grep -aE '^(bad|seed) '); sleep 1
  echo "th $th c $c $1: $R | $(awk '{g=$4;f=$7;s=$NF}END{print "given",g+0,"fell back",f+0,"stopped",s+0}' $E)"; rm -f $E
done; done; done
