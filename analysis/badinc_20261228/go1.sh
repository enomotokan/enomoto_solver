#!/bin/bash
# 1 節: 1T を 3 列並べて流し、終わってから 4T を 1 列で流す
cd "$(dirname "$0")"
for i in 0 1 2; do python3 run.py jobs_a$i.json res_a$i.jsonl & done; wait
python3 run.py jobs_t4.json res_t4.jsonl
echo GO1_DONE
