#!/bin/bash
# 段 3 の co-100 の族分け (LP が 10 秒で終わらなければ本数を半分にして解き直す)、段 4 (今のカットを長く回す)、始めから混ぜる、壊し型の 35 問、bppc4-08 の対照。
# 途中で止めても、済んだものは飛ばして続けられる
cd "$(dirname "$0")"; H="co-100 neos-911970 neos-1456979 rococoC10-001000 bppc4-08"; L="ENOMOTO_T_MIP_PACKCUT_SECS=300 ENOMOTO_T_MIP_PACKCUT_LPCAP=10"
printf '%s\n' mdkgc mc dkg mkc mgc mdc | xargs -P 3 -I{} python3 run.py co_{} 1{}z 1 900 co-100 $L
python3 run.py long 1n 3 600 $H ENOMOTO_T_MIP_CUT_ROUNDS=100000 ENOMOTO_T_MIP_CUT_STALL=1000 ENOMOTO_T_MIP_CUT_TIME_FRAC=0.5
python3 run.py strict 1mdkgczs 3 600 pack ENOMOTO_T_MIP_PACKCUT_LPCAP=10
python3 run.py mix_mc bmcz 3 600 co-100 ENOMOTO_T_MIP_PACKCUT_LPCAP=10
python3 run.py mix_mdkgc bmdkgcz 3 600 co-100 ENOMOTO_T_MIP_PACKCUT_LPCAP=10
for i in 1 2 3; do for a in d mc; do python3 run.py serial$i-$a 1$a 1 600 bppc4-08 ENOMOTO_T_MIP_PACKCUT_CUT=52; done; done
echo 次済み
