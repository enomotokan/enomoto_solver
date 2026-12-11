#!/bin/bash
# 確かめ (1 スレッド・600 秒): 試作 ENOMOTO_MIP_NODELP_BFRT_GROUP=h + 計数
cd "$(dirname "$0")"
PY=/home/user/enomoto_solver/.venv/bin/python
export RUN1_THREADS=1 OPENBLAS_NUM_THREADS=1 NODELP_CFG_HDIAG="ENOMOTO_MIP_NODELP_BFRT_GROUP=h" NODELP_CFG_CDIAG="ENOMOTO_MIP_NODELP_BFRT_GROUP=c" NODELP_CFG_C2DIAG="ENOMOTO_MIP_NODELP_BFRT_GROUP=c"
for p in supportcase42 app1-2; do
  $PY run1.py rep.jsonl ${CFG:-hdiag} $p 600 0
done
