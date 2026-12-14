#!/bin/bash
# HEAD5 の 2026-12-13 の依頼: PRBCLQ=2 の (A) 版 (clqo) を P58 + lcgproof の 69 問 (plan4 の C と同じ組) で既定と比べる。
# 3 台で分ける: bash analysis/worse_dual3_20261212/plan7.sh <k> (k = 0, 1, 2、リポジトリの根から)。結果は res_p7_<k>.jsonl。
# 問題を名前順に並べ、k 番目から 3 つおきに取る。同じ (問題, 種) の def・clqo は同じ台で回す。
# 1T は種 1、4T は揺れが大きいので種 1・2。60 秒。同時に 1 つ。止まったら同じコマンドで続きから。
set -u
k=$1
cd "$(dirname "$0")/../.."
export OPENBLAS_NUM_THREADS=1 RW_OUT=res_p7_$k.jsonl
for v in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $v; done
D=analysis/worse_dual3_20261212
has() { grep -q "\"problem\": \"$1\", \"arm\": \"ours\", \"threads\": \"$2\", \"tl\": $3, \"tag\": \"$4\"" $D/$RW_OUT 2>/dev/null; }
one() { # 問題 スレッド 秒 印 環境変数...
  local p=$1 th=$2 tl=$3 tag=$4; shift 4
  has $p $th $tl.0 $tag || RW_TAG=$tag .venv/bin/python $D/run.py ours $th $tl $p "$@"
}
P="$(cat analysis/rowsymh_20261210/p58.txt) 10teams assign1-5-8 bnatt500 chromaticindex1024-7 chromaticindex512-7 glass-sc mas74 mas76 mik-250-20-75-4 milo-v12-6-r2-40-1 misc07 neos-2978193-inde neos-3555904-turama neos5 neos859080 net12 noswot ns1208400 wachplan"
MINE=$(echo $P | tr ' ' '\n' | sort -u | awk -v k=$k '(NR-1)%3==k')
for p in $MINE; do
  one $p 1 60 def_s1 ENOMOTO_T_MIP_SEED=1
  one $p 1 60 clqo_s1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_PRBCLQ=2
done
for s in 1 2; do for p in $MINE; do
  one $p 4 60 def_s$s ENOMOTO_T_MIP_SEED=$s
  one $p 4 60 clqo_s$s ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_PRBCLQ=2
done; done
echo plan7-$k-done
