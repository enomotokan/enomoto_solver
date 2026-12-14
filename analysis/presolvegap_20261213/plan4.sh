#!/bin/bash
# plan4: 型 E の直しの試作 (8 節)。形: ed = 既定、ebm = PRBENUM=bm (7 節)、ebmt = PRBENUM=bmt (bm + 8 節の Thompson 抽出)。2026-12-14
# 引数 a: P58 + lcgproof 1T 種 1 60 秒。引数 b: P58 + lcgproof 4T 種 1 60 秒
# リポジトリの根から: bash analysis/presolvegap_20261213/plan4.sh a|b。止まったら同じコマンドで続きから
set -u
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${HS116:-/root/hs116}
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../.."
D=analysis/presolvegap_20261213
mapfile -t P < <({ cat analysis/rowsymh_20261210/p58.txt; tr " " "\n" < analysis/eqlit_20261209/lcgproof.txt; } | awk 'NF && !s[$1]++')
if [ "$1" = a ]; then
  a=(); for p in "${P[@]}"; do for t in ed ebm ebmt; do a+=("$p:1:1:$t"); done; done
  OUT=res4_p58l_t1.jsonl TL=60 python3 $D/run.py "${a[@]}"
else
  a=(); for p in "${P[@]}"; do for t in ed ebm ebmt; do a+=("$p:4:1:$t"); done; done
  OUT=res4_p58l_t4.jsonl TL=60 python3 $D/run.py "${a[@]}"
fi
echo all-done-plan4-$1
