#!/bin/bash
# HEAD5 の 2026-12-13 の依頼: PRBCLQ の D の腕 2 (ENOMOTO_MIP_PRBCLQ=2、組 1 本あたりの成果で窓を止める) と niemur の CLQACT
# (リポジトリの根から: bash analysis/worse_dual3_20261212/plan5.sh)。同時に 1 つ。止まったら同じコマンドで続きから (res_p5.jsonl にある組を飛ばす)。
# plan4 の後に他の人の src の変更が入ったので、基準 (def) もこの版で回し直す
# D2. 探りが変わる P58 の 9 問を def・clqr、1T・4T、種 1〜3、60 秒。nursesched は def・clqr 600 秒
# C2. neos-5195221-niemur 1T 600 秒 def・clqact (plan4 は名前の誤りで読めずに落ちた)
set -u
cd "$(dirname "$0")/../.."
export OPENBLAS_NUM_THREADS=1 RW_OUT=res_p5.jsonl
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
D=analysis/worse_dual3_20261212
has() { grep -q "\"problem\": \"$1\", \"arm\": \"ours\", \"threads\": \"$2\", \"tl\": $3, \"tag\": \"$4\"" $D/res_p5.jsonl 2>/dev/null; }
one() { # 問題 スレッド 秒 印 環境変数...
  local p=$1 th=$2 tl=$3 tag=$4; shift 4
  has $p $th $tl.0 $tag || RW_TAG=$tag .venv/bin/python $D/run.py ours $th $tl $p "$@"
}
CLQ="30n20b8 air03 bnatt500 cvs16r128-89 mzzv42z neos-1456979 neos-960392 neos8 ns1116954"
for th in 1 4; do for s in 1 2 3; do for p in $CLQ; do
  one $p $th 60 def_s$s ENOMOTO_T_MIP_SEED=$s
  one $p $th 60 clqr_s$s ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_PRBCLQ=2
done; done; done
for th in 1 4; do
  one nursesched-medium-hint03 $th 600 def
  one nursesched-medium-hint03 $th 600 clqr ENOMOTO_MIP_PRBCLQ=2
done
one neos-5195221-niemur 1 600 def; one neos-5195221-niemur 1 600 clqact ENOMOTO_MIP_CLQACT=1
echo plan5-done
