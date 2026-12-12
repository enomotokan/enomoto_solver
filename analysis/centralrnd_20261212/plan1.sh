#!/bin/bash
# 試作 CENTRALRND の組 (crb = CENTRALRND=gl + IPMRND_GRACE=1 + IPM_MODE=1) と既定を、irish-electricity と worse_primal の悪いままの問題で比べる (2026-12-12)。
# リポジトリの根から: bash analysis/centralrnd_20261212/plan1.sh。止まったら同じコマンドで続きから (run.py は済んだ行を飛ばす)
set -u
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${HS116:-/root/hs116}
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../.."
D=analysis/centralrnd_20261212
a=(irish-electricity:1:1:crb irish-electricity:4:1:def)
for p in neos-2746589-doon rd-rplusc-21 map16715-04 splice1k1 supportcase10 nursesched-medium-hint03; do a+=("$p:1:1:def" "$p:1:1:crb"); done
for p in neos-848589 map10 supportcase12; do a+=("$p:4:1:def" "$p:4:1:crb"); done
OUT=res.jsonl TL=600 python3 $D/run.py "${a[@]}"
echo all-done-plan1
