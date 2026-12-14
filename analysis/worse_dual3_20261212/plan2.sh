#!/bin/bash
# LIFTSPP の確かめ (リポジトリの根から: bash analysis/worse_dual3_20261212/plan2.sh)。同時に 1 つ。止まったら同じコマンドで続きから (res_lift.jsonl にある組を飛ばす)
# 1. toguru・nursesched の lift 1T・4T 600 秒 (既定は res.jsonl・rel240d)、nursesched の探りの上限なし (cap0) 1T 600 秒
# 2. 持ち上げの働く P58 の 7 問 (liftscan.out) を def・lift、1T・4T、種 1〜3、60 秒
# 3. lcgproof の 2 問を def・lift、1T・4T、種 1、300 秒
set -u
cd "$(dirname "$0")/../.."
export OPENBLAS_NUM_THREADS=1 RW_OUT=res_lift.jsonl
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
D=analysis/worse_dual3_20261212
has() { grep -q "\"problem\": \"$1\", \"arm\": \"ours\", \"threads\": \"$2\", \"tl\": $3, \"tag\": \"$4\"" $D/res_lift.jsonl 2>/dev/null; }
one() { # 問題 スレッド 秒 印 環境変数...
  local p=$1 th=$2 tl=$3 tag=$4; shift 4
  has $p $th $tl.0 $tag || RW_TAG=$tag .venv/bin/python $D/run.py ours $th $tl $p "$@"
}
for th in 1 4; do
  one neos-4763324-toguru $th 600 lift ENOMOTO_MIP_LIFTSPP=1
  one nursesched-medium-hint03 $th 600 lift ENOMOTO_MIP_LIFTSPP=1
done
one nursesched-medium-hint03 1 600 cap0 ENOMOTO_MIP_PRBCMP_CAP=0
for th in 1 4; do for s in 1 2 3; do for p in drayage-100-23 drayage-25-23 mzzv42z neos-1456979 neos8 physiciansched6-2 roll3000; do
  one $p $th 60 def_s$s ENOMOTO_T_MIP_SEED=$s
  one $p $th 60 lift_s$s ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_LIFTSPP=1
done; done; done
for th in 1 4; do for p in neos-3555904-turama net12; do
  one $p $th 300 def ; one $p $th 300 lift ENOMOTO_MIP_LIFTSPP=1
done; done
echo plan2-done
