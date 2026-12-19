#!/bin/bash
# 新しい既定から restore・nra・両方を外した形 (1 スレッド、種 1〜3、600 秒、ログつき)
cd "$(dirname "$0")"
R="ENOMOTO_MIP_RESTORE_MAP=0 ENOMOTO_MIP_HL2_D2=0"; N="ENOMOTO_MIP_NODEROWS_ADAPT=0 ENOMOTO_MIP_NRA_SHARE=0"
for s in 1 2 3; do
  python3 solve.py new new-restore $s 600 $R
  python3 solve.py new new-nra $s 600 $N
  python3 solve.py new new-nra-restore $s 600 $R $N
done
