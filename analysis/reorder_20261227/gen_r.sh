#!/bin/bash
# P58 の ×1・q1・q2 を reorder_mps.py (rcm) で並べ直した __r・__q1r・__q2r を .miplib_cache に作る
C=/home/user/enomoto_solver/.miplib_cache; R=$(dirname $(readlink -f $0))
for p in $(python3 -c "import json;print(' '.join(sorted({j[0].split('__')[0] for j in json.load(open('$R/../frac_20261226/jobs_oq_t1.json'))})))"); do
  for v in "" __q1 __q2; do [ -s $C/$p${v:-__}r.mps ] || nice python3 -I $R/reorder_mps.py $C/$p$v.mps $C/$p${v:-__}r.mps rcm; done
done
