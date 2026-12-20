#!/bin/bash
# 二分探索の答え f281fa7b8 (ENUM_ADAPT=1st・NODEROWS_ADAPT=r0k23p・NRA_SHARE=1 の既定化) の 2 つを先端で 1 つずつ切る
D=$(dirname "$(readlink -f "$0")")
SEEDS=3 TL=450 bash $D/series.sh tip ENOMOTO_MIP_NODEROWS_ADAPT=0
SEEDS=3 TL=450 bash $D/series.sh tip ENOMOTO_MIP_ENUM_ADAPT=0
