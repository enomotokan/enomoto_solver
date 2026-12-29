#!/bin/bash
# queue1・queue2 を途中で止めて組み直した列 (12-29 11:55)。1: 打ち切り値を渡した証明だけの時間 2: 残った問題の部品の入り切り 3: 並びに弱い 2 問
K=neos-3627168-kasai; R=$K,app1-1,neos-911970
python3 run2.py 1 3 neos-911970,$K,app1-1,supportcase33,neos17,beasleyC3,roll3000 --cut=1 --who=ours --arm=co:
python3 run2.py 1 3 $R --who=ours --arm="mr:ENOMOTO_T_CUTSEL_MIN_REL=0"
python3 run2.py 1 3 $R --who=ours --arm="ts:ENOMOTO_T_MIP_TREE_SEP_RATE=0"
python3 run2.py 1 1 neos-1122047 --q=0 --reorder=1
python3 run2.py 1 2 neos-1122047 --q=2,3 --reorder=1
python3 run2.py 1 2 neos-1122047 --q=2,3,240 --reorder=1 --who=ours --arm="nc:ENOMOTO_MIP_NO_CUTS=1"
python3 run2.py 1 2 neos-1122047 --q=2,3,240 --reorder=1 --who=ours --arm="nr:ENOMOTO_MIP_OBJPROBE=pc;ENOMOTO_MIP_ROOTLCG=0"
python3 run2.py 1 2 n2seq36q --q=2,3 --reorder=1
python3 run2.py 1 3 $R --who=highs --hopt="hnosep:mip_allow_cut_separation_at_nodes=false"
python3 run2.py 1 3 $R --who=highs --hopt="hnosb:mip_pscost_minreliable=0"
echo "### 全部済み"
