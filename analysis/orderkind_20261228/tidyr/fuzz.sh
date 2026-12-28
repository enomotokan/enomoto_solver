#!/bin/bash
# 案 A と r を入れた形の確かめ一式。bash tidyr/fuzz.sh <python/ の置き場> <ログの置き場>。結果は tidyr/fuzz_*.txt
SO=$1 L=$2; H=$(cd "$(dirname "$0")" && pwd); ET=/home/user/es_tip; export OPENBLAS_NUM_THREADS=1; mkdir -p $L
AR=ENOMOTO_MIP_REORDER_TIDY=1,ENOMOTO_MIP_CLQEXT_ORDER=r; D=ENOMOTO_T_MIP_CLQEXT_CAP_DIV=20
cd $L; for a in "" "ENOMOTO_MIP_REORDER_TIDY=1 ENOMOTO_MIP_CLQEXT_ORDER=r"; do n=check_default${a:+_ar}.txt; PYTHONPATH=$SO python $ET/analysis/protoscreen_20261124/check_default.py $a > $H/$n 2>&1; tail -n1 $H/$n; done
one() { T=$1 v=$2; shift 2; echo "$(basename $1 .py) ${*:2} T=$T $v | $(env ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_REL_GAP=1e-9 ENOMOTO_MIP_THREADS=$T ${v//,/ } PYTHONPATH=$SO python $* 2>&1 | tail -n1)"; }
export -f one; export SO
R=/home/user/enomoto_solver/analysis/reorder_20261227/fuzz_reorder.py; C=$H/fuzz_clqcap.py
for T in 1 4; do for v in $AR,$D $AR,$D,ENOMOTO_MIP_REORDER=a ${AR/=r/=l},$D; do echo "$T $v $C 1500 1000"; done
for v in $AR $AR,$D,ENOMOTO_MIP_REORDER=a; do echo "$T $v $R 1000 30000"; echo "$T $v $R 200 30000 big"; done; done | xargs -P 2 -L 1 bash -c 'one "$@"' _ > $H/fuzz_order.txt
cat $H/fuzz_order.txt
for T in 1 4; do for a in ar arcap; do v=$AR; [ $a = arcap ] && v=$AR,$D,ENOMOTO_MIP_REORDER=a; bash $ET/scripts/fuzz_all.sh $T $v $a $SO $L > $H/fuzz_all_${a}_t$T.txt 2>&1; echo "fuzz_all T=$T $a: 行 $(wc -l < $H/fuzz_all_${a}_t$T.txt) rc=0 でない $(grep -vc 'rc=0 panic 0' $H/fuzz_all_${a}_t$T.txt)"; done; done
