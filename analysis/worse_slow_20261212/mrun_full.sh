#!/bin/bash
# worse_slow の M 全体の比べ (PRBSIMPLE: D・PS=fcn)、分担 1 台ぶん。分担表は mshards_full.json (問題 48、4T、種 1・2、600 秒)。
# 同じ問題の 2 つの腕と 2 つの種は同じ台で続けて回す (問題 → 種 → 腕の順)。11 問の比べで PSfn は D より悪かった (1.063) ので外した。
# 使い方 (リポジトリの根から、測定用にビルドした版の python で):
#   OPENBLAS_NUM_THREADS=1 timeout 6900 bash analysis/worse_slow_20261212/mrun_full.sh <台の名前 FcsJ|JMEY|FpGQ>
# 結果は analysis/worse_slow_20261212/res_mfull_<台>.jsonl。1 台およそ 5 時間なので、終了コード 124 なら同じ命令をもう一度 (済んだ組は飛ばす)。
set -e
S="$1"
D="$(cd "$(dirname "$0")" && pwd)"
P=$(python3 -c "import json,sys;print(' '.join(json.load(open('$D/mshards_full.json'))['shards'][sys.argv[1]]))" "$S")
R="$D/run.py"
for p in $P; do
    for s in 1 2; do
        RW_OUT="res_mfull_$S.jsonl" RW_SEED=$s RW_TAG=D python "$R" ours 4 600 "$p"
        RW_OUT="res_mfull_$S.jsonl" RW_SEED=$s RW_TAG=PS python "$R" ours 4 600 "$p" ENOMOTO_MIP_PRBSIMPLE=fcn
    done
done
echo "mrun_full $S done"
