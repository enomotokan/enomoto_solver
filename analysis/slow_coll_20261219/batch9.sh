#!/bin/bash
# 新しい既定 (f2b7f88bb、ROOTRESTART2=mew・TREEEFF=rpshgf) の上の gaula 1T、900 秒、種 1〜3: NODEROWS_ADAPT=0 (± TRGCUT=1) で解けるか (gaula.md 11 節)
D=$(dirname "$(readlink -f "$0")")
export TL=900 BISREV=f2b7f88bb OUT=$D/logs/vf2b7
bash $D/series.sh main ENOMOTO_MIP_NODEROWS_ADAPT=0 ENOMOTO_MIP_CUTORIGIN=1
bash $D/series.sh main ENOMOTO_MIP_NODEROWS_ADAPT=0 ENOMOTO_MIP_TRGCUT=1 ENOMOTO_MIP_CUTORIGIN=1
