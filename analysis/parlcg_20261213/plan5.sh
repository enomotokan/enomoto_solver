#!/bin/bash
# plan5: 診断 `MIP: SHRINK` (7 節の続き、HEAD5 経由の利用者の観点) で、腕ごとの前処理の終わり・根の LP の終わり・根の終わりの
# 暫定解・根の被約費用の固定・自由な列を集める (2026-12-13)。形: d5 = 既定、h5 = h4、u5 = hu、v5 = hv。P58 + lcgproof・4T・種 1・60 秒
# リポジトリの根から: bash analysis/parlcg_20261213/plan5.sh。止まったら同じコマンドで続きから
set -u
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${HS116:-/root/hs116}
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../.."
D=analysis/parlcg_20261213
mapfile -t P < <({ cat analysis/rowsymh_20261210/p58.txt; tr " " "\n" < analysis/eqlit_20261209/lcgproof.txt; } | awk 'NF && !s[$1]++')
a=(); for p in "${P[@]}"; do for t in d5 h5 u5 v5; do a+=("$p:4:1:$t"); done; done
OUT=res5_p58l.jsonl TL=60 python3 $D/run.py "${a[@]}"
echo all-done-plan5
