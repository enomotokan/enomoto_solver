#!/bin/bash
# P58 の種 2・3 (1 スレッド・4 スレッド、60 秒、plain と nbgh)。止まっても同じコマンドで続きから (run58.py が済んだ行を飛ばす)
cd "$(dirname "$0")"
PY=/home/user/enomoto_solver/.venv/bin/python
export OPENBLAS_NUM_THREADS=1
RUN1_THREADS=1 $PY run58.py p58_t1.jsonl nbgh 2 3
RUN1_THREADS=4 $PY run58.py p58_t4.jsonl nbgh 2 3
