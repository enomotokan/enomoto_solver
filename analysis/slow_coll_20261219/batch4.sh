#!/bin/bash
# f281fa7b8 の上で 2 つの既定化のどちらが効くか、と先端で両方を切った形 (種 3、450 秒)
D=$(dirname "$(readlink -f "$0")")
export SEEDS=3 TL=450
BISREV=f281fa7b8 OUT=$D/logs/f281 bash $D/series.sh bis ENOMOTO_MIP_NODEROWS_ADAPT=0
BISREV=f281fa7b8 OUT=$D/logs/f281 bash $D/series.sh bis ENOMOTO_MIP_ENUM_ADAPT=0
bash $D/series.sh tip ENOMOTO_MIP_NODEROWS_ADAPT=0 ENOMOTO_MIP_ENUM_ADAPT=0
