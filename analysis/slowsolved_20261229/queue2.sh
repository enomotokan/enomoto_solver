#!/bin/bash
# queue1 (PID $1) の後: 並びに弱い 2 問の残りと、neos-1122047 の腕 (nc: 根のカットなし、nr: カットの間の乱数の丸めと根の LCG なし)
while kill -0 "$1" 2>/dev/null; do sleep 3; done
A="1 2 neos-1122047 --q=0,2,3,240 --reorder=1"
python3 run2.py 1 1 neos-1122047 --q=0 --reorder=1
python3 run2.py $A
python3 run2.py $A --who=ours --arm="nc:ENOMOTO_MIP_NO_CUTS=1"
python3 run2.py $A --who=ours --arm="nr:ENOMOTO_MIP_OBJPROBE=pc;ENOMOTO_MIP_ROOTLCG=0"
python3 run2.py 1 2 n2seq36q --q=2,3 --reorder=1
echo "### 全部済み"
