#!/bin/bash
# 手が当たる問題の秒の比べ: bash run1.sh <MPS の置き場>。切 2 回 (d0・d1) と手 k・l・p・n・m・h (a、t は仕様待ちなので外す)。4T 種 1 を一回りしてから、種 2・並べ替え 1、1T
cd "$(dirname "$0")"; M=$1
A="neos-2746589-doon lotsize neos-4300652-rahue traininstance2 traininstance6 neos-3555904-turama nexp-150-20-8-5 mc11 thor50dday p200x1188c tr12-30 n5-3 beavma beasleyC3 sp150x300d dws008-01 50v-10 cost266-UUE b1c1s1 neos-4413714-turia neos-5195221-niemur"
for c in "4 1" "1 1" "4 2" "4 q1" "1 2" "1 q1"; do set -- $c; python3 ab.py $M 300 $1 $2 d0=0,a=klpnmh,d1=0 $A || exit; done
