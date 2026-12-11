#!/bin/bash
# LCGOBJSTEP の比べ (HEAD5 の依頼、2026-12-11)。リポジトリの根から: bash analysis/savsched_oom_20261211/plan.sh
# 同時に 1 つ。2 時間で止まったら同じコマンドで続きから (run.py は同じ名前の行を飛ばす)。
# 1) savsched1 4T 種 2・3、600 秒 (落ちないことの確かめ) → res_sav.jsonl
# 2) lcgproof の 19 問 (analysis/lcgproof_20261207/picked.json)、1T・4T、種 1、300 秒 → res_proof.jsonl
# 3) P58 (analysis/rowsymh_20261210/p58.txt)、1T・4T、種 1・2、60 秒 → res_p58.jsonl
set -u
export OPENBLAS_NUM_THREADS=1
cd "$(dirname "$0")/../.."
D=analysis/savsched_oom_20261211
a=(); for s in 2 3; do for t in def os; do a+=("savsched1:4:$s:$t"); done; done
OUT=res_sav.jsonl TL=600 python3 $D/run.py "${a[@]}"
mapfile -t P < <(python3 -c "import json;[print(x['problem']) for x in json.load(open('analysis/lcgproof_20261207/picked.json'))['picked']]")
a=(); for p in "${P[@]}"; do for th in 1 4; do for t in def os; do a+=("$p:$th:1:$t"); done; done; done
OUT=res_proof.jsonl TL=300 python3 $D/run.py "${a[@]}"
mapfile -t P < analysis/rowsymh_20261210/p58.txt
a=(); for p in "${P[@]}"; do for s in 1 2; do for th in 1 4; do for t in def os; do a+=("$p:$th:$s:$t"); done; done; done; done
OUT=res_p58.jsonl TL=60 python3 $D/run.py "${a[@]}"
