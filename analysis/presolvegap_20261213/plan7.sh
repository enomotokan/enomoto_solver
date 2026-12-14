#!/bin/bash
# plan7: LAZYPROBE (FKBv、src/mip/lazyprobe.rs) と PRBCLQ=2v の 4 問の比べ (13 節)。形: ed = 既定、c2v = PRBCLQ=2v、lz = LAZYPROBE=1、lzv = 両方。2026-12-14
# 問題: nursesched-sprint02・nursesched-medium-hint03・neos-3555904-turama・eil33-2。1T、種 1、300 秒
# リポジトリの根から: bash analysis/presolvegap_20261213/plan7.sh。止まったら同じコマンドで続きから
set -u
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${HS116:-/root/hs116}
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../.."
D=analysis/presolvegap_20261213
a=(); for p in nursesched-sprint02 eil33-2 neos-3555904-turama nursesched-medium-hint03; do for t in ed c2v lz lzv; do a+=("$p:1:1:$t"); done; done
OUT=res7_clq.jsonl TL=300 python3 $D/run.py "${a[@]}"
echo all-done-plan7
