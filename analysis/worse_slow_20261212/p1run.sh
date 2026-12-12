#!/bin/bash
# P1 (ENOMOTO_MIP_PRBENUM) の比べ: ex9・ns1760995 を 1T 600 秒で、既定 (PRBSIMPLE=fcn)・fc (列挙を戻す)・fc+k・fc+ka。
# 使い方 (リポジトリの根から): OPENBLAS_NUM_THREADS=1 timeout 6900 bash analysis/worse_slow_20261212/p1run.sh
set -e
R="$(cd "$(dirname "$0")" && pwd)/run.py"
for p in ex9 ns1760995; do
    RW_OUT=res_p1.jsonl RW_TAG=D python "$R" ours 1 600 "$p"
    RW_OUT=res_p1.jsonl RW_TAG=fc python "$R" ours 1 600 "$p" ENOMOTO_MIP_PRBSIMPLE=fc
    RW_OUT=res_p1.jsonl RW_TAG=fck python "$R" ours 1 600 "$p" ENOMOTO_MIP_PRBSIMPLE=fc ENOMOTO_MIP_PRBENUM=k
    RW_OUT=res_p1.jsonl RW_TAG=fcka python "$R" ours 1 600 "$p" ENOMOTO_MIP_PRBSIMPLE=fc ENOMOTO_MIP_PRBENUM=ka
done
echo p1run done
