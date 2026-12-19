#!/bin/bash
# TREEFAST の速さ: 6 問を 1T で、前の形 (TREEFAST=0) と既定を続けて 60 秒ずつ (NODEPROF 付き) → prof/<問題>.{old,new}.np.log、
# 4T は 3 問 → prof/<問題>.{old4,new4}.np.log。集計は python speed.py。リポジトリの根から bash analysis/effaudit_20261204/speed.sh
cd "$(dirname "$0")"
for n in neos-3046615-murg gen-ip002 neos-2657525-crna markshare_4_0 mik-250-20-75-4 30n20b8; do
  python prof2.py $n 60 1 old ENOMOTO_MIP_TREEFAST=0
  python prof2.py $n 60 1 new
done
for n in neos-3046615-murg gen-ip002 neos-2657525-crna; do
  python prof2.py $n 60 4 old4 ENOMOTO_MIP_TREEFAST=0
  python prof2.py $n 60 4 new4
done
