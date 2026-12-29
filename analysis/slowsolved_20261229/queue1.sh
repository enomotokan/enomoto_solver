#!/bin/bash
# --cut=1 (run2.py): 最適値の相対 1e-4 だけ下を打ち切り値として渡し、証明だけの時間を測る (当方 ENOMOTO_MIP_CUTOFF)。HiGHS の objective_bound は MIP に効かなかった (節点数が同じ) ので当方だけ
# 部品の入り切り: 先に回っている計測 (PID $1) が終わってから、当方 3 腕と HiGHS 3 腕を 6 問 × 3 並びに 1T・3 本並列で回す
while kill -0 "$1" 2>/dev/null; do sleep 3; done
P=neos-911970,roll3000,neos-3627168-kasai,app1-1,beasleyC3,neos17
python3 run2.py 1 3 $P --who=highs --hopt="hnosep:mip_allow_cut_separation_at_nodes=false"
python3 run2.py 1 3 $P --who=highs --hopt="hnorst:mip_allow_restart=false"
python3 run2.py 1 3 $P --who=highs --hopt="hnosb:mip_pscost_minreliable=0"
python3 run2.py 1 3 $P --who=ours --arm="ts:ENOMOTO_T_MIP_TREE_SEP_RATE=0"
python3 run2.py 1 3 $P --who=ours --arm="sb:ENOMOTO_T_MIP_SB_BASE=100000;ENOMOTO_T_MIP_SB_QUOT=0.5"
python3 run2.py 1 3 $P --who=ours --arm="mr:ENOMOTO_T_CUTSEL_MIN_REL=0"
echo "### 全部済み"
