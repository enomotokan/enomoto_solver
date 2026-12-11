#!/bin/bash
# 文字 l の比べ (HEAD5 の依頼、2026-12-11)。plan.sh の lcgproof と P58 に腕 ol (LCGOBJSTEP=ol) を足す。リポジトリの根から: bash analysis/savsched_oom_20261211/plan2.sh
# 同時に 1 つ。2 時間で止まったら同じコマンドで続きから。結果は res_proof.jsonl・res_p58.jsonl に足す
set -u
export OPENBLAS_NUM_THREADS=1
cd "$(dirname "$0")/../.."
D=analysis/savsched_oom_20261211
mapfile -t P < <(python3 -c "import json;[print(x['problem']) for x in json.load(open('analysis/lcgproof_20261207/picked.json'))['picked']]")
a=(); for p in "${P[@]}"; do for th in 1 4; do a+=("$p:$th:1:ol"); done; done
OUT=res_proof.jsonl TL=300 python3 $D/run.py "${a[@]}"
mapfile -t P < analysis/rowsymh_20261210/p58.txt
a=(); for p in "${P[@]}"; do for s in 1 2; do for th in 1 4; do a+=("$p:$th:$s:ol"); done; done; done
OUT=res_p58.jsonl TL=60 python3 $D/run.py "${a[@]}"
