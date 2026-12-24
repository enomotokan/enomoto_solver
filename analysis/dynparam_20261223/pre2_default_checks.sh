#!/bin/bash
# 束を既定にした版の確かめ (環境変数なし): 1T の決定性 (20 問 × 2 回) と fuzz 一式 1T・4T。リポジトリの根から: bash analysis/dynparam_20261223/pre2_default_checks.sh <作業の置き場>
W=$1; D=analysis/dynparam_20261223
python3 - <<P
import json
P="10teams binkar10_1 blend2 drayage-25-23 fiber h80x6320d mas76 mik-250-20-75-4 misc07 neos17 neos-3083819-nubu noswot nu25-pr12 p200x1188c qiu qnet1 roll3000 rout swath1 neos-860300".split()
j=[[p,"ours",1,200,f"def{k}",{}] for p in P for k in (1,2)]
for i in range(4): json.dump(j[i::4],open(f"$W/dd_{i}.json","w"))
P
for i in 0 1 2 3; do python3 $D/run_dc.py $W/dd_$i.json $W/dd_res_$i.jsonl > $W/dd_$i.log 2>&1 & done; wait
cat $W/dd_res_?.jsonl > $D/res_pre2defdet.jsonl
python3 - <<P
import json
R={(r["tag"],r["problem"]):r["result"] for r in map(json.loads,open("$D/res_pre2defdet.jsonl"))}
p=sorted({k[1] for k in R}); k=("status","nodes","objective","bound")
print("決定性",len(p),"問 違う:",[(q,[[R[t,q][x] for x in k] for t in ("def1","def2")]) for q in p if any(R["def1",q][x]!=R["def2",q][x] for x in k)])
P
F=$(pwd)/analysis/tickscan_20261224/fuzz.sh
for T in 1 4; do J=4; [ $T = 4 ] && J=2; echo "== fuzz ${T}T 既定"; bash $F $T ENOMOTO_X=1 pre2def $(pwd)/python $W/fuzzdef $J; done > $D/fuzz_pre2def.txt 2>&1
grep -c "rc=0 panic 0 |.*\(bad 0\|mismatches 0\)" $D/fuzz_pre2def.txt; echo DEFCHECKS DONE; date
