#!/bin/bash
# plan5: 試作 PRBCLQ=2s (9 節) の 4 問の確かめ。形: ed = 既定、c2 = PRBCLQ=2 (worse_dual3 の 7 節の clqo)、c2s = PRBCLQ=2s。2026-12-14
# 問題: nursesched-sprint02・nursesched-medium-hint03・neos-3555904-turama・eil33-2。1T・4T、種 1、300 秒
# リポジトリの根から: bash analysis/presolvegap_20261213/plan5.sh。止まったら同じコマンドで続きから
set -u
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${HS116:-/root/hs116}
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../.."
D=analysis/presolvegap_20261213
a=(); for th in 1 4; do for p in nursesched-sprint02 eil33-2 neos-3555904-turama nursesched-medium-hint03; do for t in ed c2 c2s; do a+=("$p:$th:1:$t"); done; done; done
OUT=res5_clq.jsonl TL=300 python3 $D/run.py "${a[@]}"
echo all-done-plan5
