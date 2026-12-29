#!/bin/bash
# arms.sh の後: (1) 壊し型 (最適値より良い解だけに限って容量を決め、実行不能まで行くか) を 35 問、(2) 効いた問題の今のカットを長く回す・始めから混ぜる
cd "$(dirname "$0")"; while pgrep -f "arms.sh co-100" >/dev/null; do sleep 3; done
H="co-100 neos-911970 neos-1456979 rococoC10-001000 bppc4-08"
python3 run.py long 1n 3 600 $H ENOMOTO_T_MIP_CUT_ROUNDS=100000 ENOMOTO_T_MIP_CUT_STALL=1000 ENOMOTO_T_MIP_CUT_TIME_FRAC=0.5
python3 run.py strict 1mdkgczs 3 600 pack
python3 run.py mix_mc bmcz 3 600 $H
python3 run.py mix_dkg bdkgz 3 600 $H
echo 次済み
