#!/bin/bash
# P58 4T で 1 回 1.25 倍を超えた 7 問を、種 1〜3 を 3 回ずつ (4 スレッド・60 秒、plain と nbgh)。rep = 種 x 10 + 回 (1〜3)
cd "$(dirname "$0")"
PY=/home/user/enomoto_solver/.venv/bin/python
export OPENBLAS_NUM_THREADS=1 RUN1_THREADS=4 PROBS=drayage-100-23,timtab1,30n20b8,pk1,gt2,physiciansched6-2,mc11
for s in 1 2 3; do for k in 1 2 3; do
  RUN1_SEED=$s $PY run58.py seven_t4.jsonl nbgh $((s * 10 + k))
done; done
