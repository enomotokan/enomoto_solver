#!/bin/bash
# カットの溜めの係数の共有 (ENOMOTO_MIP_POOLSHARE、既定で入) の確かめ (2026-12-12)。
# リポジトリの根から: bash analysis/notsolved4t_20261212/plan4.sh。止まったら同じコマンドで続きから (run.py は済んだ行を飛ばす)
set -u
export OPENBLAS_NUM_THREADS=1
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../.."
D=analysis/notsolved4t_20261212
[ -s $D/ps_check_default.out ] || python analysis/protoscreen_20261124/check_default.py > $D/ps_check_default.out 2>&1
mapfile -t P < analysis/rowsymh_20261210/p58.txt
# 1T: 共有は木のスレッドの間だけなので道筋は同じはず (同じビルドの切 share0 と比べる)
a=(); for p in "${P[@]}"; do a+=("$p:1:1:def" "$p:1:1:share0"); done
OUT=res_det_ps.jsonl TL=60 python3 $D/run.py "${a[@]}"
# メモリ: 4T で止まっていた問題 (比べ先は res2.jsonl = 共有なしのビルド)
a=(); for p in neos-4413714-turia s100 splice1k1 proteindesign122trx11p8 square41; do a+=("$p:4:1:def"); done
OUT=res3.jsonl TL=600 python3 $D/run.py "${a[@]}"
# P58 4T の時間: 入と切 (share0) を交互に
a=(); for p in "${P[@]}"; do a+=("$p:4:1:def" "$p:4:1:share0"); done
OUT=res_p58t4_ps.jsonl TL=60 python3 $D/run.py "${a[@]}"
echo all-done-plan4
