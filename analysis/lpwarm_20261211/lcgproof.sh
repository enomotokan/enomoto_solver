#!/bin/bash
# lcgproof の 19 問 (analysis/lcgproof_20261207/picked.json)、1T・4T、300 秒、種 1、plain と nbgh。止まっても同じコマンドで続きから
cd "$(dirname "$0")"
PY=/home/user/enomoto_solver/.venv/bin/python
export OPENBLAS_NUM_THREADS=1 TL=300 PROBS=10teams,assign1-5-8,bnatt500,chromaticindex1024-7,chromaticindex512-7,glass-sc,mas74,mas76,mik-250-20-75-4,milo-v12-6-r2-40-1,misc07,neos-2978193-inde,neos-3555904-turama,neos5,neos859080,net12,noswot,ns1208400,wachplan
RUN1_THREADS=1 $PY run58.py lcgproof_t1.jsonl nbgh 1
RUN1_THREADS=4 $PY run58.py lcgproof_t4.jsonl nbgh 1
