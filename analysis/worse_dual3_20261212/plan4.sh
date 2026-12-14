#!/bin/bash
# HEAD5 の 2026-12-12 夜の依頼: LIFTSPP=c (持ち上げた行をカットの溜めに入れる形) と CLQACT の比べ (リポジトリの根から: bash analysis/worse_dual3_20261212/plan4.sh)。
# 同時に 1 つ。止まったら同じコマンドで続きから (res_p4.jsonl にある組を飛ばす)
# A. LIFTSPP=c: 持ち上げの起きる P58 の 7 問 (liftscan.out) を def・liftc、1T・4T、種 1〜3、60 秒。turama・net12 は 300 秒。toguru・nursesched は liftc 600 秒
# B. LIFTSPP=c の fuzz 一式 (liftcfuzz.sh)
# D. PRBCLQ の窓の形の比べ (下)
# C. CLQACT (ENOMOTO_MIP_CLQACT=1): P58 + lcgproof の 69 問 (clqscan.sh と同じ) を def・clqact、1T・4T、種 1、60 秒。niemur 1T 600 秒
set -u
cd "$(dirname "$0")/../.."
export OPENBLAS_NUM_THREADS=1 RW_OUT=res_p4.jsonl
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
D=analysis/worse_dual3_20261212
has() { grep -q "\"problem\": \"$1\", \"arm\": \"ours\", \"threads\": \"$2\", \"tl\": $3, \"tag\": \"$4\"" $D/res_p4.jsonl 2>/dev/null; }
one() { # 問題 スレッド 秒 印 環境変数...
  local p=$1 th=$2 tl=$3 tag=$4; shift 4
  has $p $th $tl.0 $tag || RW_TAG=$tag .venv/bin/python $D/run.py ours $th $tl $p "$@"
}
LIFT="drayage-100-23 drayage-25-23 mzzv42z neos-1456979 neos8 physiciansched6-2 roll3000"
for th in 1 4; do for s in 1 2 3; do for p in $LIFT; do
  one $p $th 60 def_s$s ENOMOTO_T_MIP_SEED=$s
  one $p $th 60 liftc_s$s ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_LIFTSPP=c
done; done; done
for th in 1 4; do
  for p in neos-3555904-turama net12; do one $p $th 300 def; one $p $th 300 liftc ENOMOTO_MIP_LIFTSPP=c; done
  one neos-4763324-toguru $th 600 liftc ENOMOTO_MIP_LIFTSPP=c
  one nursesched-medium-hint03 $th 600 liftc ENOMOTO_MIP_LIFTSPP=c
done
bash $D/liftcfuzz.sh
P="$(cat analysis/rowsymh_20261210/p58.txt) 10teams assign1-5-8 bnatt500 chromaticindex1024-7 chromaticindex512-7 glass-sc mas74 mas76 mik-250-20-75-4 milo-v12-6-r2-40-1 misc07 neos-2978193-inde neos-3555904-turama neos5 neos859080 net12 noswot ns1208400 wachplan"
one niemur 1 600 def; one niemur 1 600 clqact ENOMOTO_MIP_CLQACT=1
for th in 1 4; do for p in $(echo $P | tr ' ' '\n' | sort -u); do
  one $p $th 60 def_s1 ENOMOTO_T_MIP_SEED=1
  one $p $th 60 clqact_s1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_CLQACT=1
done; done
# D. PRBCLQ の窓の形 (成果 ÷ 手間が基準の率を下回るまで窓を足す、組は 100 · 非零まで): 探りが変わる P58 の 9 問を def・clqw、1T・4T、種 1〜3、60 秒
CLQ="30n20b8 air03 bnatt500 cvs16r128-89 mzzv42z neos-1456979 neos-960392 neos8 ns1116954"
for th in 1 4; do for s in 1 2 3; do for p in $CLQ; do
  one $p $th 60 def_s$s ENOMOTO_T_MIP_SEED=$s
  one $p $th 60 clqw_s$s ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_PRBCLQ=1
done; done; done
for th in 1 4; do one nursesched-medium-hint03 $th 600 clqw ENOMOTO_MIP_PRBCLQ=1; done
echo plan4-done
