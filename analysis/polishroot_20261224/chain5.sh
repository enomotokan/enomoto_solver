#!/bin/bash
# f・g の検査 → P58 の種 2・3 の数え (4 本並列、既定には診断 g) → 直列の比べ (既定 / a)。bash chain5.sh <作業用の置き場>
set -u; cd "$(dirname "$0")"; S=$1; A=$PWD; R=$(cd ../..; pwd); date -u
for v in off f g a; do (cd $R; python3 analysis/protoscreen_20261124/check_default.py $([ $v = off ] || echo ENOMOTO_MIP_POLISH_ROOT=$v) > $A/check_default5_$v.txt 2>&1); echo "check_default $v rc $?: $(tail -1 check_default5_$v.txt)"; done
for T in 1 4; do echo "== f ${T}T"; (cd $R; bash analysis/tickscan_20261224/fuzz.sh $T ENOMOTO_MIP_POLISH_ROOT=f f $R/python $S/fuzz_f $([ $T = 1 ] && echo 4 || echo 1)); done > fuzz_f.txt 2>&1; echo "fuzz f 済み"; date -u
for v in off a f p; do for T in 1 4; do echo "smallcoef $v ${T}T $(cd $R; env PYTHONPATH=$R/python ENOMOTO_MIP_THREADS=$T $([ $v = off ] || echo ENOMOTO_MIP_POLISH_ROOT=$v) ENOMOTO_MIP_REL_GAP=1e-9 OPENBLAS_NUM_THREADS=1 python3 analysis/highsfix_20261211/fuzz_smallcoef.py 2000 0 5 2>/dev/null | tee $S/sc_${v}_$T.log | tail -1)"; done; done | tee smallcoef5.txt
python3 - $S <<'P'
import json, sys
J = [[j[0], s, 120, 1, "p58def", {"ENOMOTO_MIP_POLISH_STATS": "v", "ENOMOTO_MIP_POLISH_ROOT": "g"}] for s in (2, 3) for j in json.load(open("jobs_p58def.json"))]
for k in range(4): json.dump(J[k::4], open(f"{sys.argv[1]}/p58d23_{k}.json", "w"))
P
par() { for k in 0 1 2 3; do python3 arms.py $S/$1_$k.json $S/res_$1_$k.jsonl > $S/$1_$k.out 2>&1 & done; wait; cat $S/res_$1_?.jsonl; }
par p58d23 > res_p58def23.jsonl; python3 pathset.py jobs $S; par p58a23 > res_p58a23.jsonl; python3 pathset.py serial | tee pathset.txt; date -u
python3 arms.py jobs_cmp.json res_cmp.jsonl > cmp.out 2>&1; date -u; python3 arms.py jobs_heavy23.json res_heavy23.jsonl > heavy23.out 2>&1; cat heavy23.out; date -u
