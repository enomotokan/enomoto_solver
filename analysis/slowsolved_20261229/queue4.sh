#!/bin/bash
# queue3 の 1 本目 (PID $1) の後。nb: 木の分離の予算なし (proofcmp 6 節の組。ROWKEEP は既定)、cs0/csco: supportcase33 の COMPSPLIT なしと、それに打ち切り値
while kill -0 "$1" 2>/dev/null; do sleep 2; done
K=neos-3627168-kasai
NB="ENOMOTO_T_MIP_TREE_SEP_RATE=0;ENOMOTO_T_MIP_TREE_SEP_TIME_FRAC=1e9;ENOMOTO_T_MIP_TREE_SEP_LP_FRAC=0;ENOMOTO_T_MIP_TREE_SEP_ROUNDS=1000000;ENOMOTO_T_MIP_NODE_CUT_ADAPT_DENSITY=0;ENOMOTO_T_MIP_HCM_NODE_SEP_FRAC=1e9;ENOMOTO_T_MIP_HCM_NODE_SEP_ROUNDS=1000000"
python3 run2.py 1 3 $K,beasleyC3,neos17,roll3000 --who=ours --arm="nb:$NB"
python3 run2.py 1 3 app1-1,neos-911970,$K --who=ours --arm="mr:ENOMOTO_T_CUTSEL_MIN_REL=0"
python3 run2.py 1 1 neos-1122047 --q=0 --reorder=1
python3 run2.py 1 2 neos-1122047 --q=2,3 --reorder=1
python3 run2.py 1 2 neos-1122047 --q=2,3,240 --reorder=1 --who=ours --arm="nc:ENOMOTO_MIP_NO_CUTS=1"
python3 run2.py 1 2 neos-1122047 --q=2,3,240 --reorder=1 --who=ours --arm="nr:ENOMOTO_MIP_OBJPROBE=pc;ENOMOTO_MIP_ROOTLCG=0"
python3 run2.py 1 2 n2seq36q --q=2,3 --reorder=1
python3 run2.py 1 3 supportcase33 --cut=1 --who=ours --arm="csco:ENOMOTO_MIP_COMPSPLIT=0"
python3 run2.py 1 3 supportcase33 --who=ours --arm="cs0:ENOMOTO_MIP_COMPSPLIT=0"
python3 run2.py 1 3 supportcase33 --who=ours --arm="nb:$NB"
echo "### 全部済み"
