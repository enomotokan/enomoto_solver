#!/bin/bash
# plan8: 試作 DET1T の `C` (前処理の連鎖の歩調合わせ、11 節) の速さと決定性 (2026-12-13)。
# 形: dc = C、dcr = dc の繰り返し、dd = 既定。P58 + lcgproof・4T・種 1・60 秒
# リポジトリの根から: bash analysis/parlcg_20261213/plan8.sh。止まったら同じコマンドで続きから
set -u
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${HS116:-/root/hs116}
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../.."
D=analysis/parlcg_20261213
mapfile -t P < <({ cat analysis/rowsymh_20261210/p58.txt; tr " " "\n" < analysis/eqlit_20261209/lcgproof.txt; } | awk 'NF && !s[$1]++')
a=(); for p in "${P[@]}"; do for t in dc dcr dd; do a+=("$p:4:1:$t"); done; done
OUT=res8_p58l.jsonl TL=60 python3 $D/run.py "${a[@]}"
echo all-done-plan8
