#!/bin/bash
# 新しい既定 (ROOTRESTART2=mew・TREEEFF=rpshgf、ee9e01135 を含む 64ef94394) の上の gaula 1T、900 秒、種 1〜3 (gaula.md 9 節)
D=$(dirname "$(readlink -f "$0")")
export TL=900 BISREV=64ef94394 OUT=$D/logs/v64ef
bash $D/series.sh main ENOMOTO_MIP_CUTORIGIN=1
bash $D/series.sh main ENOMOTO_MIP_TRGCUT=1 ENOMOTO_MIP_CUTORIGIN=1
bash $D/series.sh main ENOMOTO_MIP_TRGCUT=1 ENOMOTO_MIP_NODEROWS_ADAPT=0 ENOMOTO_MIP_CUTORIGIN=1
bash $D/series.sh main ENOMOTO_MIP_NODEROWS_ADAPT=0 ENOMOTO_MIP_CUTORIGIN=1
