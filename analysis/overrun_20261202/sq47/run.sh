#!/bin/bash
# square47 の時間の守り方の前後比べ (11 節)。前 = ENOMOTO_MIP_DLSTRICT=epwf (直す前の既定)、後 = 既定 (epwfsz)。
# tsolve.py は m.solve の前後の時刻 (Python から見た秒) と、ソルバーの「solve returned ... after」を出す
cd "$(dirname "$0")/../../.."
D=analysis/overrun_20261202/sq47
for tl_th in "60 1" "60 4" "600 1"; do
  set -- $tl_th
  for arm in before after; do
    f=$D/t_${arm}_${2}t_${1}.log
    [ -s $f ] && grep -q "PY after solve" $f && continue
    E=""; [ $arm = before ] && E="ENOMOTO_MIP_DLSTRICT=epwf"
    env $E ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=1 python $D/tsolve.py .miplib_cache/square47.mps $1 $2 > $f 2>&1
    echo "$arm ${2}T ${1}s: $(grep -h 'PY after solve\|solve returned' $f | tr '\n' ' ')"
  done
done
