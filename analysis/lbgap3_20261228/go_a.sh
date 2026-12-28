#!/bin/bash
# 当方 (8337328007、/home/user/es_ou) と HiGHS を 3 問 × ×1・q1・q2 × 4T・1T、60 秒で回す。リポジトリの根から: bash analysis/lbgap3_20261228/go_a.sh
d=analysis/lbgap3_20261228; P=""; for p in mod011 graphdraw-domain cost266-UUE; do for v in "" __q1 __q2; do P="$P $p$v"; done; done
python3 analysis/removeC_20261224/run_s6.py $d/jobs_a.json $d/res_a.jsonl /home/user/es_ou 1
for th in 4 1; do OPENBLAS_NUM_THREADS=1 python3 $d/hrun.py $d/res_h.jsonl 60 $th $P; done
