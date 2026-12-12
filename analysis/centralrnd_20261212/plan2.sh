#!/bin/bash
# HEAD5 の依頼 (2026-12-12): 既定化を諮る前に B (crb) の害を見る。
# 1) supportcase12 4T を def と crb で 2 回ずつ (同じ種を別の出力に分けて繰り返す)
# 2) P58 (60 秒) と lcgproof の P58 に無い 11 問 (300 秒) を 1T・4T、def と crb で。根の LP の秒も result.root_lp_time に残る
# リポジトリの根から: bash analysis/centralrnd_20261212/plan2.sh。止まったら同じコマンドで続きから (run.py は済んだ行を飛ばす)
set -u
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${HS116:-/root/hs116}
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../.."
D=analysis/centralrnd_20261212
for r in a b; do OUT=res_sc12$r.jsonl TL=600 python3 $D/run.py supportcase12:4:1:def supportcase12:4:1:crb; done
mapfile -t P < analysis/rowsymh_20261210/p58.txt
for t in 1 4; do
  a=(); for p in "${P[@]}"; do a+=("$p:$t:1:def" "$p:$t:1:crb"); done
  OUT=res_p58.jsonl TL=60 python3 $D/run.py "${a[@]}"
done
L=(bnatt500 chromaticindex1024-7 chromaticindex512-7 glass-sc milo-v12-6-r2-40-1 neos-2978193-inde neos-3555904-turama neos859080 net12 ns1208400 wachplan)
for t in 1 4; do
  a=(); for p in "${L[@]}"; do a+=("$p:$t:1:def" "$p:$t:1:crb"); done
  OUT=res_lcgp.jsonl TL=300 python3 $D/run.py "${a[@]}"
done
echo all-done-plan2
