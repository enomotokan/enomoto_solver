#!/bin/bash
# 試作 ENOMOTO_MIP_TRGCUT (gaula.md 7 節) の gaula の確かめ: 1T 種 1〜3 と、4T の既定・試作 (900 秒)。版は本の作業木 (main)
D=$(dirname "$(readlink -f "$0")")
export TL=900
bash $D/series.sh main ENOMOTO_MIP_TRGCUT=1
TH=4 bash $D/series.sh main
TH=4 bash $D/series.sh main ENOMOTO_MIP_TRGCUT=1
