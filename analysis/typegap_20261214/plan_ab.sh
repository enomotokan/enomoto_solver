#!/bin/bash
# plan_ab: 候補 A・B の試作の損の確かめ (README 3.2.4・3.2.5 節)。形: td = 既定、tf = FJ_FRESH=1 (B)、tl = LIFTSPP=m (A)。2026-12-14
# 引数: a = 1T 種 1、b = 1T 種 2、c = 4T 種 1、d = 4T 種 2 (どれも P58 + lcgproof、60 秒)。同じ問題の 3 つの形は続けて同じ台で回す
# 追加 (README 3.2.7 節): e・f・g・h は a・b・c・d と同じ組で、形 td = 既定、ts = SIZE2 + ACTCOMP、tsf = SIZE2 + ACTCOMP + FJ_FRESH (a〜d と版が違ってよいように既定 td も同じ版で回す)
# 追加 (README 3.2.11 節): i・j は 1T 種 1・2 で、形 td = 既定、tz = SIZE2 だけ、tc = ACTCOMP だけ (ts の 1T の遅れの元を分ける)
# リポジトリの根から: bash analysis/typegap_20261214/plan_ab.sh a|b|c|d。止まったら同じコマンドで続きから
set -u
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${HS116:-/root/hs116}
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../.."
D=analysis/typegap_20261214
mapfile -t P < <({ cat analysis/rowsymh_20261210/p58.txt; tr " " "\n" < analysis/eqlit_20261209/lcgproof.txt; } | awk 'NF && !s[$1]++')
case "$1" in a|e|i) th=1; s=1;; b|f|j) th=1; s=2;; c|g) th=4; s=1;; d|h) th=4; s=2;; *) echo "a|b|c|d|e|f|g|h|i|j"; exit 1;; esac
case "$1" in a|b|c|d) T="td tf tl"; R=res_ab;; i|j) T="td tz tc"; R=res_zc;; *) T="td ts tsf"; R=res_as;; esac
a=(); for p in "${P[@]}"; do for t in $T; do a+=("$p:$th:$s:$t"); done; done
GD=$(git rev-parse --git-dir); printf "pid %s\nwhat typegap plan_ab %s\n" $$ "$1" > "$GD/measuring"
OUT=${R}_t${th}_s${s}.jsonl TL=60 python3 $D/run.py "${a[@]}"
rm -f "$GD/measuring"
echo all-done-plan_ab-$1
