#!/bin/bash
# HEAD5 の依頼 (2026-12-20、利用者の判断「A + B2」): 試作 ENOMOTO_MIP_OBJCLQ (B2)・ENOMOTO_MIP_SMSRESTART (A) を同じ台で既定と並べて測る。
# リポジトリの根から: WT=<試作を build した作業木> bash analysis/slow_coll_20261219/pigeon/plan.sh。止まったら同じコマンドで続きから (run.py は済んだ行を飛ばす)。
# 1) SMS の効く 5 問 (analysis/deep_murg_20261203、rel240b の段階 2) を既定と A だけ (a) で 120 秒 (A は最初の求解で機械があれば何もしない、の確かめ)
# 2) coll2017 で費用がクリークに散る形 (objclq_scan.py の ising・ising2 > 0) の 18 問を既定と A+B2 (ab) で 600 秒
# 3) P58 (analysis/rowsymh_20261210/p58.txt) を既定と ab で 60 秒
# 4) coll2017 で set packing の行に費用 < 0 の列が直に入る形 (pack > 0、2) に無いもの) の 20 問を既定と ab で 300 秒
set -u
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${HS116:-/root/hs116}
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../../.."
D=analysis/slow_coll_20261219/pigeon
S=(lectsched-5-obj ic97_potential neos-3046615-murg neos-5107597-kakapo timtab1)
for t in 1 4; do a=(); for p in "${S[@]}"; do a+=("$p:$t:1:def" "$p:$t:1:a"); done; OUT=res_sms.jsonl TL=120 python3 $D/run.py "${a[@]}"; done
mapfile -t I < $D/set_ising.txt
for t in 1 4; do a=(); for p in "${I[@]}"; do a+=("$p:$t:1:def" "$p:$t:1:ab"); done; OUT=res_ising.jsonl TL=600 python3 $D/run.py "${a[@]}"; done
mapfile -t P < analysis/rowsymh_20261210/p58.txt
for t in 1 4; do a=(); for p in "${P[@]}"; do a+=("$p:$t:1:def" "$p:$t:1:ab"); done; OUT=res_p58.jsonl TL=60 python3 $D/run.py "${a[@]}"; done
mapfile -t K < $D/set_pack.txt
for t in 1 4; do a=(); for p in "${K[@]}"; do a+=("$p:$t:1:def" "$p:$t:1:ab"); done; OUT=res_pack.jsonl TL=300 python3 $D/run.py "${a[@]}"; done
echo all-done-plan
