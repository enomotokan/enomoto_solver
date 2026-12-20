#!/bin/bash
# 環境変数で切った当たり (種 3、上限 450 秒。0.2.1 の種 3 は 181.7 秒)
D=$(dirname "$(readlink -f "$0")")
export SEEDS=3 TL=450
bash $D/series.sh tip ENOMOTO_MIP_NODEROWS_ADAPT=r0k23p
bash $D/series.sh tip ENOMOTO_MIP_LCGBANK=0
bash $D/series.sh tip ENOMOTO_MIP_SB_NO_DEGEN_SKIP=1
