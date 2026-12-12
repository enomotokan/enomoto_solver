#!/bin/bash
# HEAD5 の 2026-12-12 の依頼の試作 3 つの比べ (リポジトリの根から: bash analysis/worse_dual3_20261212/plan3.sh)。同時に 1 つ。
# 止まったら同じコマンドで続きから (res_p3.jsonl にある組を飛ばす)
# A. PRBCLQ (ENOMOTO_MIP_PRBCLQ=1): 探りが変わる P58 の 9 問 (clqscan.out) を def・clq、1T・4T、種 1〜3、60 秒。lcgproof の 2 問 300 秒。nursesched 600 秒
# B. LIFTSPP=lp: 持ち上げの働く P58 の 6 問 (liftscan.out) を def・liftlp、1T・4T、種 1〜3、60 秒。lcgproof の 2 問 300 秒。toguru 600 秒
# C. zerohalf + ZH_PRUNE (ENOMOTO_MIP_NO_ZEROHALF=0 ENOMOTO_MIP_ZH_PRUNE=1): netdiversion 1T 600 秒、P58 全 58 問 1T 種 1 60 秒 (def と zhp)
set -u
cd "$(dirname "$0")/../.."
export OPENBLAS_NUM_THREADS=1 RW_OUT=res_p3.jsonl
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
D=analysis/worse_dual3_20261212
has() { grep -q "\"problem\": \"$1\", \"arm\": \"ours\", \"threads\": \"$2\", \"tl\": $3, \"tag\": \"$4\"" $D/res_p3.jsonl 2>/dev/null; }
one() { # 問題 スレッド 秒 印 環境変数...
  local p=$1 th=$2 tl=$3 tag=$4; shift 4
  has $p $th $tl.0 $tag || RW_TAG=$tag .venv/bin/python $D/run.py ours $th $tl $p "$@"
}
CLQ="30n20b8 air03 bnatt500 cvs16r128-89 mzzv42z neos-1456979 neos-960392 neos8 ns1116954"
LIFT="drayage-100-23 drayage-25-23 mzzv42z neos-1456979 neos8 physiciansched6-2 roll3000"
ZH="ENOMOTO_MIP_NO_ZEROHALF=0 ENOMOTO_MIP_ZH_PRUNE=1"
for th in 1 4; do for s in 1 2 3; do for p in $(echo $CLQ $LIFT | tr ' ' '\n' | sort -u); do
  one $p $th 60 def_s$s ENOMOTO_T_MIP_SEED=$s
  echo " $CLQ " | grep -q " $p " && one $p $th 60 clq_s$s ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_PRBCLQ=1
  echo " $LIFT " | grep -q " $p " && one $p $th 60 liftlp_s$s ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_LIFTSPP=lp
done; done; done
one netdiversion 1 600 zhp $ZH
for p in $(cat analysis/rowsymh_20261210/p58.txt); do
  one $p 1 60 def_s1 ENOMOTO_T_MIP_SEED=1
  one $p 1 60 zhp_s1 ENOMOTO_T_MIP_SEED=1 $ZH
done
for th in 1 4; do
  for p in chromaticindex1024-7 neos-3555904-turama; do one $p $th 300 def; one $p $th 300 clq ENOMOTO_MIP_PRBCLQ=1; done
  one net12 $th 300 def; one net12 $th 300 liftlp ENOMOTO_MIP_LIFTSPP=lp
  one nursesched-medium-hint03 $th 600 clq ENOMOTO_MIP_PRBCLQ=1
  one neos-4763324-toguru $th 600 liftlp ENOMOTO_MIP_LIFTSPP=lp
done
echo plan3-done
