#!/bin/bash
# 上位 15 問 + neos-5188808-nattai を perf の鎖つきで 1T・250 秒 (割合を見るだけなので軽い問題は 3 本並べ、重い問題は 1 本ずつ)
cd "$(dirname "$0")"
export PERFDIR=/home/user/perf_w2 SODIR=/home/user/es_fp/python/enomoto_solver SRCWT=es_fp WT=/home/user/es_fp
LIGHT=cryptanalysiskb128n5obj16,cryptanalysiskb128n5obj14,thor50dday,neos-3024952-loue,cost266-UUE,neos-3555904-turama,eilA101-2,lotsize,neos-5188808-nattai
HEAVY=neos-3402454-bohle,ns1760995,s100,proteindesign122trx11p8,supportcase12,square47,s250r10
python3 prof.py 1 250 3 $LIGHT; for p in ${LIGHT//,/ }; do python3 agg.py $p 25 > out/$p.txt; done
python3 prof.py 1 250 1 $HEAVY; for p in ${HEAVY//,/ }; do python3 agg.py $p 25 > out/$p.txt; done
echo 終わり
