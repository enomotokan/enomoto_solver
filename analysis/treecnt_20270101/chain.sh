#!/bin/bash
# クリークの残り → D → 小さな木 (種 1)
cd "$(dirname "$0")"; S=/home/user/treecnt_dump
python3 run_gub.py $S clq 1 200; python3 run_gub.py $S dis 1 120; python3 run_gub.py $S tree 1 120; echo CHAINDONE
