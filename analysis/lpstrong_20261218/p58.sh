#!/bin/bash
# 試作 ENOMOTO_MIP_CLQEXT_ROWS の P58 1T 60 秒の時間 (def・cr)。リポジトリの根から: bash analysis/lpstrong_20261218/p58.sh。止まったら同じコマンドで続きから
set -u
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${HS116:-/root/hs116}
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../.."
D=analysis/lpstrong_20261218
mapfile -t P < analysis/rowsymh_20261210/p58.txt
a=(); for p in "${P[@]}"; do a+=("$p:1:1:def" "$p:1:1:cr"); done
OUT=res_p58.jsonl TL=60 python3 $D/run.py "${a[@]}"
