#!/bin/bash
# 試作 ENOMOTO_MIP_CLQEXT_ROWS の nursesched の系統 1T 600 秒 種 1 (def・cr)。HEAD5 の依頼 (0.2.1 では解けて今は遅い・時間切れの問題)。
# リポジトリの根から: bash analysis/lpstrong_20261218/nurse.sh。止まったら同じコマンドで続きから
set -u
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${HS116:-/root/hs116}
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../.."
a=(); for p in nursesched-sprint02 nursesched-medium04 nursesched-sprint-hidden09 nursesched-sprint-late03; do a+=("$p:1:1:def" "$p:1:1:cr"); done
OUT=res_nurse.jsonl TL=600 python3 analysis/lpstrong_20261218/run.py "${a[@]}"
