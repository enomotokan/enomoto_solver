#!/bin/bash
# plan6: DET1T の `P` (前処理の主の LCG でも LINLEARN の門を手間の時計で数える、9 節) の確かめ (2026-12-13)。
# 形: dp = 新しい既定 (onilkWP)、dpr = dp の繰り返し (決定性)、dw = 前の形 (onilkW)。P58 + lcgproof・4T・種 1・60 秒
# リポジトリの根から: bash analysis/parlcg_20261213/plan6.sh。止まったら同じコマンドで続きから
set -u
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${HS116:-/root/hs116}
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../.."
D=analysis/parlcg_20261213
mapfile -t P < <({ cat analysis/rowsymh_20261210/p58.txt; tr " " "\n" < analysis/eqlit_20261209/lcgproof.txt; } | awk 'NF && !s[$1]++')
a=(); for p in "${P[@]}"; do for t in dp dpr dw; do a+=("$p:4:1:$t"); done; done
OUT=res6_p58l.jsonl TL=60 python3 $D/run.py "${a[@]}"
echo all-done-plan6
