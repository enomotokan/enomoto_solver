#!/bin/bash
# 効いた問題の族分け: mc (今の MIR とクリークだけ = 対照)、d・k・g (1 つの族だけ)、dkg (箱詰めの族だけ)、all は sep の all。同時に 3 本まで
cd "$(dirname "$0")"; while pgrep -f "run.py all" >/dev/null; do sleep 3; done
for a in mc dkg d k g m c; do python3 run.py arm_$a 1${a}z 3 600 "$@" ENOMOTO_T_MIP_PACKCUT_SECS=120; done
