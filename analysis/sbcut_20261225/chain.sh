#!/bin/bash
# 暫定解の打ち切り値で 4 つの腕、続けて既知の最適値の打ち切り値で b・c (a・t は打ち切り値を使わない)
python3 run.py 3 res.jsonl 600 "" abct inc
python3 run.py 3 res.jsonl 600 "" bc ub
