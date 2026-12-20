#!/bin/bash
# neos-826650 4T 600 秒: 再始動の後の対称性・DEPDROP の切り分け (同時に 1 つだけ)
cd "$(dirname "$0")"
W=/home/user/es_slow2; M=$W/.miplib_cache/neos-826650.mps
run() { n=$1; shift; python3 tsrun2.py $W $M 4 600 logs/neos-826650_${n}_t4.log "$@" > logs/neos-826650_${n}_t4.json; echo "$n $(cat logs/neos-826650_${n}_t4.json)"; }
run symrestart ENOMOTO_MIP_HO6_SYMRESTART=1
run depdrop0 ENOMOTO_MIP_DEPDROP=0
run norestart ENOMOTO_MIP_NO_RESTART=1
run dd0_symr ENOMOTO_MIP_DEPDROP=0 ENOMOTO_MIP_HO6_SYMRESTART=1
