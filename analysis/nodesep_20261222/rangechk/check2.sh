#!/bin/bash
# nodesep 5.21: 範囲の確かめの試作 =2 (目的の大きさに対する利得) の確かめ。作業木 /home/user/es_nt (6f299199cd + 診断 + =2)。
cd "$(dirname "$0")"
export PYTHONPATH=/home/user/es_nt/python OPENBLAS_NUM_THREADS=1
for v in 1 2; do
  for a in "-0.001 71240 7124000503 100000 1" "1e-6 71240 7124000503 100000 1"; do ENOMOTO_T_DUAL_RANGE_CHECK=$v python3 ../../smallcoef_20261211/mini2.py $a | sed "s/^/mini2 rc=$v /"; done
done
for v in 1 2; do
  ENOMOTO_T_DUAL_RANGE_CHECK=$v ENOMOTO_MIP_THREADS=1 python3 fuzz_cmp.py 2000 0 > fuzz_rc$v.jsonl 2> fuzz_rc$v.err
done
