#!/bin/bash
# 試作 AGEFIT の比べ (confbudget.md の 5 節): 途中で止まっても続きから
cd "$(dirname "$0")"
export OPENBLAS_NUM_THREADS=1
python3 cb_run.py jobs_agefit.json res_agefit.jsonl
