#!/bin/bash
# 既定を 1 つ外すと速くなる問題の調べ (analysis/whyoff_20261130): 1 スレッド、ENOMOTO_MIP_LOG つきで解き、ログを logs/<問題>_<設定>_s<種>.log.gz に。
# bash analysis/whyoff_20261130/run.sh 秒 問題 設定... (設定: def | nra | alns | w (TREEEFF の w) | i (ALNS の i) | dlog (既定 + 予算のログ) | wi | nd (ik 既定化の後の既定 + 行の診断) | ndb (nd + NODEROWS_ADAPT_B=0.36: f を ALNS 外しの回に近づける確かめ))
cd "$(dirname "$0")/../.."
T=$1; p=$2; shift 2
L=analysis/whyoff_20261130/logs
for s in 1 2 3; do
  for c in "$@"; do
    case $c in def) X="";; nra) X="ENOMOTO_MIP_NODEROWS_ADAPT=0 ENOMOTO_MIP_NRA_SHARE=0";; alns) X="ENOMOTO_MIP_ALNS=0";; w) X="ENOMOTO_MIP_TREEEFF=rpshgw ENOMOTO_MIP_TREE_RESTART_LOG=1";; i) X="ENOMOTO_MIP_ALNS=1bi ENOMOTO_MIP_ALNS_BUDGET_LOG=1";; dlog) X="ENOMOTO_MIP_ALNS_BUDGET_LOG=1";; wi) X="ENOMOTO_MIP_TREEEFF=rpshgw ENOMOTO_MIP_ALNS=1bi ENOMOTO_MIP_ALNS_BUDGET_LOG=1";; nd) X="ENOMOTO_MIP_ROWSRC_LOG=1";; ndb) X="ENOMOTO_T_MIP_NODEROWS_ADAPT_B=0.36 ENOMOTO_MIP_ROWSRC_LOG=1";; x) X="ENOMOTO_MIP_NODEROWS_ADAPT=r0k23px";; xy) X="ENOMOTO_MIP_NODEROWS_ADAPT=r0k23pxy";; xyv) X="ENOMOTO_MIP_NODEROWS_ADAPT=r0k23pxyv";; u) X="ENOMOTO_MIP_NODEROWS_ADAPT=r0k23pu";; ua) X="ENOMOTO_MIP_NODEROWS_ADAPT=r0k23pua";; esac
    [ -f $L/${p}_${c}_s$s.log.gz ] && continue
    r=$(python analysis/presize240_20261127/vlog.py $p 1 $T ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_LOG=1 $X 2> $L/${p}_${c}_s$s.log)
    echo "$p $c s$s | $r" | tee -a analysis/whyoff_20261130/runs.txt
    gzip -f $L/${p}_${c}_s$s.log
  done
done
