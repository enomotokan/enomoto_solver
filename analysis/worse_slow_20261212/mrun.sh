#!/bin/bash
# worse_slow の M の比べ (PRBSIMPLE: D・PS=fcn・PSfn=fn)、分担 1 台ぶん。分担表は mshards.json (問題 11、4T、種 1・2、600 秒)。
# 同じ問題の 3 つの腕と 2 つの種は同じ台で続けて回す (問題 → 種 → 腕の順)。
# 使い方 (リポジトリの根から、測定用にビルドした版の python で):
#   OPENBLAS_NUM_THREADS=1 timeout 6900 bash analysis/worse_slow_20261212/mrun.sh <台の名前 FcsJ|JMEY|FpGQ>
# 結果は analysis/worse_slow_20261212/res_m_<台>.jsonl。終了コード 124 (6900 秒で切れた) なら同じ命令をもう一度 (済んだ組は飛ばす)。
set -e
S="$1"
D="$(cd "$(dirname "$0")" && pwd)"
P=$(python3 -c "import json,sys;print(' '.join(json.load(open('$D/mshards.json'))['shards'][sys.argv[1]]))" "$S")
R="$D/run.py"
for p in $P; do
    for s in 1 2; do
        RW_OUT="res_m_$S.jsonl" RW_SEED=$s RW_TAG=D python "$R" ours 4 600 "$p"
        RW_OUT="res_m_$S.jsonl" RW_SEED=$s RW_TAG=PS python "$R" ours 4 600 "$p" ENOMOTO_MIP_PRBSIMPLE=fcn
        RW_OUT="res_m_$S.jsonl" RW_SEED=$s RW_TAG=PSfn python "$R" ours 4 600 "$p" ENOMOTO_MIP_PRBSIMPLE=fn
    done
done
echo "mrun $S done"
