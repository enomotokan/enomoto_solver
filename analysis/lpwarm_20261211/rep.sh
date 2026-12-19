#!/bin/bash
# 再現 (1 スレッド・種なし・600 秒): 既定 + 計数 (+ ノードの LP の書き出し) と nbg + 計数
cd "$(dirname "$0")"
PY=/home/user/enomoto_solver/.venv/bin/python
export RUN1_THREADS=1 OPENBLAS_NUM_THREADS=1
for p in supportcase42 app1-2; do
  NODELP_CFG_DDUMP="ENOMOTO_MIP_NODELP_DUMP=$PWD/dumps/$p" $PY run1.py rep.jsonl ddump $p 600 0
  $PY run1.py rep.jsonl nbgdiag $p 600 0
done
