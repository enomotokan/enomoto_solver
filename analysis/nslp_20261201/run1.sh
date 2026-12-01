#!/bin/bash
# ns1644855 の根の LP の比べ (1 スレッド、前処理の後の問題): HiGHS (前処理なし・双対単体法) と当方 (MIP の根の LP、段階ごとの計時つき)。
# リポジトリの根から: bash analysis/nslp_20261201/run1.sh <書き出した問題のある場所>。ログは analysis/nslp_20261201/logs/ (圧縮して残す)。
cd "$(dirname "$0")/../.."
D=$1; L=analysis/nslp_20261201/logs; mkdir -p $L
for c in def ds; do
  .venv/bin/python analysis/nslp_20261201/highs_lp.py $D/ns_$c.mps 900 > $L/highs_$c.log 2>&1
done
for c in def ds; do
  case $c in def) E="ENOMOTO_X=1";; ds) E="ENOMOTO_MIP_DEPDROP=s";; esac
  .venv/bin/python analysis/nodewarm_20261129/ns_run1.py ns1644855 700 1 $L/ours_$c.log ENOMOTO_PROF_PHASES_EXT=1 ENOMOTO_PROF_PHASES_EXT_WORK=1 ENOMOTO_SIMPLEX_LUCLOCK_LOG=1 $E
done
