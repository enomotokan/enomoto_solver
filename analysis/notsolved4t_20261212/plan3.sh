#!/bin/bash
# LCGLEAFLEN の比べ先 (同じビルドで ENOMOTO_MIP_LCGLEAFLEN=0) と、mzzv42z の 1T のゆれの確かめ (2026-12-12)
set -u
export OPENBLAS_NUM_THREADS=1
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../.."
D=analysis/notsolved4t_20261212
[ -s $D/lf0_check_default.out ] || python analysis/protoscreen_20261124/check_default.py ENOMOTO_MIP_LCGLEAFLEN=0 > $D/lf0_check_default.out 2>&1
mapfile -t P < analysis/rowsymh_20261210/p58.txt
a=(); for p in "${P[@]}"; do a+=("$p:1:1:leaf0"); done
OUT=res_det_lf.jsonl TL=60 python3 $D/run.py "${a[@]}"
OUT=res_det_lf_rep.jsonl TL=60 python3 $D/run.py mzzv42z:1:1:def 30n20b8:1:1:def
echo all-done-plan3
