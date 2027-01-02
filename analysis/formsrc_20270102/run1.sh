#!/bin/bash
# 手が当たる問題の秒の比べ: bash run1.sh <MPS の置き場>。切 2 回 (d0・d1)。doon・lotsize・rahue の 4T 種 1 は前の版で測った
# 初めに、足す行の形の比べ (k = 根の初めに破れる行だけ、k2 = カットのループの後、K = 問題の行、g = 一般の形)。次に手 k・l・p・n・m・h (a)
cd "$(dirname "$0")"; M=$1
K="nexp-150-20-8-5 thor50dday beasleyC3 50v-10 tavua mc11 n5-3"
B="neos-3555904-turama traininstance2 traininstance6 neos-4413714-turia dws008-01 neos-5195221-niemur"
F="germanrr tr12-30 cost266-UUE b1c1s1 p200x1188c beavma sp150x300d"
D="neos-2746589-doon lotsize neos-4300652-rahue"
python3 ab.py $M 300 4 1 d0=0,c=c,d1=0 app1-2 co-100 || exit
python3 ab.py $M 300 4 1 d0=0,l=l,d1=0 lotsize exp-1-500-5-5 || exit
python3 ab.py $M 300 4 1 d0=0,k=k,k2=k2,K=K,g=g,d1=0 ${K#*thor50dday } || exit   # nexp・thor50dday は前の版で測った。g だけ測り直す
python3 ab.py $M 300 4 1 d0=0,g=g nexp-150-20-8-5 thor50dday || exit
python3 ab.py $M 300 4 2 d0=0,c=c,d1=0 app1-2 || exit; python3 ab.py $M 300 1 1 d0=0,c=c,d1=0 app1-2 || exit
for c in "4 1" "4 2" "1 1"; do set -- $c; python3 ab.py $M 300 $1 $2 d0=0,l=l,d1=0 tr12-30 lotsize exp-1-500-5-5 || exit; done
python3 ab.py $M 300 4 1 d0=0,d=d,d1=0 neos-5093327-huahum || exit
python3 ab.py $M 300 4 1 d0=0,a=klpnmh,d1=0 $F || exit
python3 ab.py $M 300 4 1 d0=0,a=klpnmh,d1=0 $B || exit
for c in "1 1" "4 2" "4 q1" "1 2" "1 q1"; do set -- $c; python3 ab.py $M 300 $1 $2 d0=0,a=klpnmh,d1=0 $D $B || exit; python3 ab.py $M 300 $1 $2 d0=0,a=klpnmh,d1=0 $F || exit; python3 ab.py $M 300 $1 $2 d0=0,k=k,k2=k2,K=K,g=g,d1=0 $K || exit; done
