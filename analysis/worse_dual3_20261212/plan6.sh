#!/bin/bash
# HEAD5 の 2026-12-13 の依頼: PRBCLQ 腕 2 の止め方を「ほかの前処理の成果 ÷ 手間」との Thompson 抽出にした形 (ENOMOTO_MIP_PRBCLQ=2、clqo) を
# plan5 と同じ組で比べる (リポジトリの根から: bash analysis/worse_dual3_20261212/plan6.sh)。同時に 1 つ。止まったら同じコマンドで続きから。
# def もこの版で回し直す
set -u
cd "$(dirname "$0")/../.."
export OPENBLAS_NUM_THREADS=1 RW_OUT=res_p6.jsonl
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
D=analysis/worse_dual3_20261212
has() { grep -q "\"problem\": \"$1\", \"arm\": \"ours\", \"threads\": \"$2\", \"tl\": $3, \"tag\": \"$4\"" $D/res_p6.jsonl 2>/dev/null; }
one() { # 問題 スレッド 秒 印 環境変数...
  local p=$1 th=$2 tl=$3 tag=$4; shift 4
  has $p $th $tl.0 $tag || RW_TAG=$tag .venv/bin/python $D/run.py ours $th $tl $p "$@"
}
CLQ="30n20b8 air03 bnatt500 cvs16r128-89 mzzv42z neos-1456979 neos-960392 neos8 ns1116954"
for th in 1 4; do for s in 1 2 3; do for p in $CLQ; do
  one $p $th 60 def_s$s ENOMOTO_T_MIP_SEED=$s
  one $p $th 60 clqo_s$s ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_PRBCLQ=2
done; done; done
for th in 1 4; do
  one nursesched-medium-hint03 $th 600 def
  one nursesched-medium-hint03 $th 600 clqo ENOMOTO_MIP_PRBCLQ=2
done
echo plan6-done
