#!/bin/bash
# P58 の走と、残ったソルバーのプロセスが無くなるのを待ち、残りと sorrell3 (300 秒、種 1〜3) を続けて直列に回す
while pgrep -f 'python3 run.py jobs_p58.json' >/dev/null || pgrep -f 'run_miplib_benchmark.py --worker-ours' >/dev/null; do sleep 2; done
sleep 3
python3 run.py jobs_p58.json res_p58.jsonl /home/user/es_g5b
python3 run.py jobs_sorrell3.json res_sorrell3.jsonl /home/user/es_g5b
