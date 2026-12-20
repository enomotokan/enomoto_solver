#!/bin/bash
# 2 回目の二分探索の答え edffe61c4 (11-29 のマージ) で既定になった候補を先端で切る (種 3、450 秒)
D=$(dirname "$(readlink -f "$0")")
export SEEDS=3 TL=450
bash $D/series.sh tip ENOMOTO_MIP_NODEROWS_ADAPT=0 ENOMOTO_MIP_TREEEFF=rpsh
bash $D/series.sh tip ENOMOTO_MIP_TREEEFF=rpsh
bash $D/series.sh tip ENOMOTO_MIP_NODEROWS_ADAPT=0 ENOMOTO_MIP_RESTORE_MAP=0 ENOMOTO_MIP_HL2_D2=0
