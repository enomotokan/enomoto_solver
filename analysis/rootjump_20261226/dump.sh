#!/bin/bash
# 既定 1T を回し、木に入ってから AT 秒 (0 = 根の終わり) ごとに問題とカットプールを書き出す (診断 ENOMOTO_MIP_DIAG_RECUTDUMP、道筋は変えない)
# bash dump.sh 作業木 置き場 問題 種 上限の秒 AT の列 [札=値 ...]
WT=$1 W=$2 P=$3 SD=$4 TL=$5 AT=$6; shift 6; mkdir -p $W; R=$(cd "$(dirname "$0")/../.." && pwd); F=$(ls $R/.miplib_cache/$P.mps* | head -1)
env OPENBLAS_NUM_THREADS=1 PYTHONPATH=$WT/python ENOMOTO_T_MIP_SEED=$SD ENOMOTO_MIP_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_DIAG_RECUTDUMP=$W/${P}_s$SD ENOMOTO_T_MIP_DIAG_RECUTDUMP_AT=$AT "$@" python3 $R/scripts/run_miplib_benchmark.py --worker-ours $F --time-limit $TL --threads 1 > $W/${P}_s$SD.log 2>&1
