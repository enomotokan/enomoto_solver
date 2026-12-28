#!/bin/bash
# 門 h の正しさの fuzz 一式 (HEAD5 の 1)
F=/home/user/enomoto_solver/analysis/reorder_20261227/fuzz_reorder.py; cd /
for T in 1 4; do for arm in def a h; do
  v=""; [ $arm != def ] && v=$arm
  for big in "" big; do N=$([ -z "$big" ] && echo 1000 || echo 200)
    echo "fuzz_reorder T=$T arm=$arm big=${big:-0} $(ENOMOTO_MIP_REORDER=$v ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_REL_GAP=1e-9 ENOMOTO_MIP_THREADS=$T OPENBLAS_NUM_THREADS=1 PYTHONPATH=/home/user/es_h/python python3 $F $N 0 $big 2>&1 | tail -25 | tr '\n' ' ')"
  done
done; done
/home/user/fz/start_loop.sh > /home/user/fz/start.out 2>&1; echo "start_loop 終わり $(wc -l < /home/user/fz/start.out) 行"
for T in 1 4; do for arm in def a h; do
  V=ENOMOTO_MIP_NOTHING=1; [ $arm != def ] && V=ENOMOTO_MIP_REORDER=$arm
  bash /home/user/es_h/scripts/fuzz_all.sh $T $V $arm /home/user/es_h/python /home/user/fz/fa 4 > /home/user/fz/fa_${arm}_t$T.out 2>&1
  echo "fuzz_all T=$T arm=$arm: rc!=0 $(grep -vc 'rc=0' /home/user/fz/fa_${arm}_t$T.out) / $(wc -l < /home/user/fz/fa_${arm}_t$T.out)"
done; done
echo 全部終わり
