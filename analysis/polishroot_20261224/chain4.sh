#!/bin/bash
# e の直しの後: smallcoef (印なし・e・a・ep)、check_default e、P58 の引き金の数え (4 本並列)、neos-873061 の 300 秒 (直列)
cd "$(dirname "$0")"; S=${1:?}; A=$PWD
for v in 0 e a ep; do echo "== smallcoef 1T POLISH_ROOT=$v"; ENOMOTO_MIP_POLISH_ROOT=$v ENOMOTO_MIP_THREADS=1 OPENBLAS_NUM_THREADS=1 python3 smallcoef.py 2000 0 2>/dev/null > $S/sc_$v.txt; tail -1 $S/sc_$v.txt; done >> fuzz_a.txt
for v in e a ep; do echo "-- 種ごとの違い 0 と $v"; diff <(grep -E "^(BAD|REFBAD)" $S/sc_0.txt) <(grep -E "^(BAD|REFBAD)" $S/sc_$v.txt); done >> fuzz_a.txt
cd ../..; python3 analysis/protoscreen_20261124/check_default.py ENOMOTO_MIP_POLISH_ROOT=ep > $A/check_default_ep.txt 2>&1; cd $A
python3 - <<'P'
import json
J=json.load(open('jobs_p58def.json'))
for k in range(4): json.dump(J[k::4],open(f'/tmp/claude-0/s/781328128300/scratchpad/p58def_{k}.json','w'))
P
for k in 0 1 2 3; do python3 arms.py $S/p58def_$k.json $S/res_p58def_$k.jsonl > $S/p58def_$k.out 2>&1 & done; wait
cat $S/res_p58def_?.jsonl > res_p58def.jsonl
python3 arms.py jobs_step4.json res_step4.jsonl > step4.out 2>&1
