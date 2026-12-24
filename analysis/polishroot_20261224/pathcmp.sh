#!/bin/bash
# P58 で引き金の引かれた問題を p・a・e で解き (4 本並列、1T・120 秒・種 1)、既定と道筋を比べる。bash pathcmp.sh <作業用の置き場>
cd "$(dirname "$0")"; S=$1; python3 p58count.py > p58count.txt
python3 - $S <<'P'
import json,re,sys
A=[];R=lambda s:{"ENOMOTO_MIP_POLISH_ROOT":s,"ENOMOTO_MIP_POLISH_STATS":"v"}
for l in open('p58count.txt'):
    m=re.match(r"(\S+) .*根の前 (\d+)\)",l)
    if m: A+=[[m[1],1,120,1,"p58"+t,R(t)] for t in (["p"] if int(m[2]) else [])+["a","e"]]
A.sort(key=lambda j:j[4]); print(len(A))
for k in range(4): json.dump(A[k::4],open(f'{sys.argv[1]}/p58arm_{k}.json','w'))
P
for k in 0 1 2 3; do python3 arms.py $S/p58arm_$k.json $S/res_p58arm_$k.jsonl > $S/p58arm_$k.out 2>&1 & done; wait
cat $S/res_p58arm_?.jsonl > res_p58arm.jsonl; python3 pathcmp.py > pathcmp.txt
