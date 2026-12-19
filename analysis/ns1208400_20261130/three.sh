#!/bin/bash
# 前処理の後の問題を旧い形に戻す refacbal (LU_REFAC_BAL=0) と、木の中の restore・nra を組み合わせて外す (1 スレッド、種 1〜3、600 秒)
cd "$(dirname "$0")"
B="ENOMOTO_LU_REFAC_BAL=0"; R="ENOMOTO_MIP_RESTORE_MAP=0 ENOMOTO_MIP_HL2_D2=0"; N="ENOMOTO_MIP_NODEROWS_ADAPT=0 ENOMOTO_MIP_NRA_SHARE=0"
for s in 1 2 3; do
  python3 solve.py new new-refacbal $s 600 $B
  python3 solve.py new new-refacbal-restore $s 600 $B $R
  python3 solve.py new new-refacbal-nra $s 600 $B $N
done
