#!/bin/bash
# plan_ab: 候補 A・B の試作の損の確かめ (README 3.2.4・3.2.5 節)。形: td = 既定、tf = FJ_FRESH=1 (B)、tl = LIFTSPP=m (A)。2026-12-14
# 引数: a = 1T 種 1、b = 1T 種 2、c = 4T 種 1、d = 4T 種 2 (どれも P58 + lcgproof、60 秒)。同じ問題の 3 つの形は続けて同じ台で回す
# リポジトリの根から: bash analysis/typegap_20261214/plan_ab.sh a|b|c|d。止まったら同じコマンドで続きから
set -u
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${HS116:-/root/hs116}
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../.."
D=analysis/typegap_20261214
mapfile -t P < <({ cat analysis/rowsymh_20261210/p58.txt; tr " " "\n" < analysis/eqlit_20261209/lcgproof.txt; } | awk 'NF && !s[$1]++')
case "$1" in a) th=1; s=1;; b) th=1; s=2;; c) th=4; s=1;; d) th=4; s=2;; *) echo "a|b|c|d"; exit 1;; esac
a=(); for p in "${P[@]}"; do for t in td tf tl; do a+=("$p:$th:$s:$t"); done; done
GD=$(git rev-parse --git-dir); printf "pid %s\nwhat typegap plan_ab %s\n" $$ "$1" > "$GD/measuring"
OUT=res_ab_t${th}_s${s}.jsonl TL=60 python3 $D/run.py "${a[@]}"
rm -f "$GD/measuring"
echo all-done-plan_ab-$1
