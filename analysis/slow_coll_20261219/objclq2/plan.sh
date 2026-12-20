#!/bin/bash
# HEAD5 の依頼 (2026-12-20): OBJCLQ を広げる試作 (g: クリーク表で分ける、n: ノードの目的の伝播でも使う) を既定・今の形 (ab) と並べる。
# 印 (tags.json): def / ab (OBJCLQ=1) / g / n / gn。既定以外はどれも SMSRESTART=1 を入れる (pigeon は案 A と組で効く、pigeon.md 5 節)。
# リポジトリの根から: WT=<試作を build した作業木> bash analysis/slow_coll_20261219/objclq2/plan.sh 組 スレッド [印...]
#   組: pigeon (pigeon 5 問) または p58 (analysis/rowsymh_20261210/p58.txt)、p58:<k>/<K> で K 分担の k 番目 (0 始まり)。
#   結果は res_<組>.jsonl (p58 の分担は res_p58_<k>.jsonl)。止まったら同じコマンドで続きから (run.py は済んだ行を飛ばす)。600 秒、種 1。
set -u
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${HS116:-/root/hs116}
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../../.."
D=analysis/slow_coll_20261219/objclq2
set_=$1; t=$2; shift 2
tags=("$@"); [ ${#tags[@]} -eq 0 ] && tags=(def ab g n gn)
case $set_ in
  pigeon) P=(pigeon-08 pigeon-10 pigeon-13 pigeon-16 pigeon-20); out=res_pigeon.jsonl;;
  p58) mapfile -t P < analysis/rowsymh_20261210/p58.txt; out=res_p58.jsonl;;
  p58:*) s=${set_#p58:}; k=${s%/*}; K=${s#*/}; mapfile -t A < analysis/rowsymh_20261210/p58.txt; P=(); for i in "${!A[@]}"; do [ $((i % K)) -eq $k ] && P+=("${A[$i]}"); done; out=res_p58_$k.jsonl;;
  *) echo "unknown set $set_"; exit 2;;
esac
a=(); for p in "${P[@]}"; do for g in "${tags[@]}"; do a+=("$p:$t:1:$g"); done; done
OUT=$out TL=600 python3 $D/run.py "${a[@]}"
echo all-done-plan
