#!/bin/bash
# 開始解 (ENOMOTO_MIP_START_FILE) を元の並びで与え、並べ直した腕で受け取られ、node_limit=1 の暫定解が開始解より悪くないかを見る
E="ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_REL_GAP=1e-9 OPENBLAS_NUM_THREADS=1 PYTHONPATH=/home/user/es_h/python"
cd /
for big in "" big; do for seed in $(seq 0 $([ -z "$big" ] && echo 99 || echo 29)); do for shuf in "" 1; do
  env $E ENOMOTO_MIP_THREADS=1 SEED=$seed SHUF=$shuf MODE=ref OUT=/home/user/fz/r.json python3 /home/user/fz/st.py $big || continue
  python3 -c "
import json;st,ob,x=json.load(open('/home/user/fz/r.json'))
if x: open('/home/user/fz/x.txt','w').write('\n'.join(map(repr,x)))
print(st,ob)" > /home/user/fz/ref.txt; read st ob < /home/user/fz/ref.txt; [ "$st" = optimal ] || continue
  for arm in a h; do for T in 1 4; do
    o=$(env $E ENOMOTO_MIP_THREADS=$T ENOMOTO_MIP_REORDER=$arm ENOMOTO_MIP_START_FILE=/home/user/fz/x.txt SEED=$seed SHUF=$shuf python3 /home/user/fz/st.py $big)
    acc=$(echo "$o" | grep -c 'accepted true'); feas=$(echo "$o" | grep -c 'MIP_START_FILE.*feasible true'); ro=$(echo "$o" | grep -c 'use reordered')
    res=$(echo "$o" | head -1 | cut -d' ' -f1-3)
    echo "big=${big:-0} seed=$seed shuf=${shuf:-0} arm=$arm T=$T ref=$ob reordered=$ro file_feasible=$feas accepted=$acc res=$res"
  done; done
done; done; done
