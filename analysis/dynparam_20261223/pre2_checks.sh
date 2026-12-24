#!/bin/bash
# 束 (4 つ) と DET1T=R の確かめ: check_default・決定性 (1T、2 回ずつ)・fuzz 一式。リポジトリの根から: bash analysis/dynparam_20261223/pre2_checks.sh <作業の置き場>
W=$1; D=analysis/dynparam_20261223; R=ENOMOTO_MIP_DET1T=onilkWPFGR
B="ENOMOTO_T_FIXPOINT_RELTOL=1e-9 ENOMOTO_MIP_TREERR=os ENOMOTO_MIP_SCIPGATE=os ENOMOTO_T_MIP_SHIFTPROP_BACKTRACKS=1000000000"
C=analysis/protoscreen_20261124/check_default.py
python3 $C > $D/check_default_pre2_def.txt 2>&1 & python3 $C $B > $D/check_default_pre2_b4.txt 2>&1 & python3 $C $R > $D/check_default_pre2_R.txt 2>&1 & wait
tail -qn1 $D/check_default_pre2_{def,b4,R}.txt
python3 - <<P
import json
P="10teams binkar10_1 blend2 drayage-25-23 fiber h80x6320d mas76 mik-250-20-75-4 misc07 neos17 neos-3083819-nubu noswot nu25-pr12 p200x1188c qiu qnet1 roll3000 rout swath1 neos-860300".split()
B=dict(x.split("=",1) for x in "$B".split()); R=dict([("$R").split("=",1)])
j=[[p,"ours",1,200,f"det_{t}{k}",e] for p in P for t,e in (("b4",B),("b4R",{**B,**R})) for k in (1,2)]
for i in range(4): json.dump(j[i::4],open(f"$W/det_{i}.json","w"))
P
for i in 0 1 2 3; do python3 $D/run_dc.py $W/det_$i.json $D/res_pre2det_$i.jsonl > /dev/null & done; wait
F=$(pwd)/analysis/tickscan_20261224/fuzz.sh; L=$W/fuzz
for a in "1 b4" "1 b4R" "4 b4"; do set -- $a; V=${B// /,}; [ $2 = b4R ] && V=$V,$R; J=4; [ $1 = 4 ] && J=2
  echo "== fuzz ${1}T $2"; bash $F $1 $V $2 $(pwd)/python $L $J; done > $D/fuzz_pre2.txt 2>&1
echo CHECKS DONE; date
