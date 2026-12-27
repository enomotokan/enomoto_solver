#!/bin/bash
# P58 の ×1・q1 を reorder_mps.py (rp) で並べ直した __rp・__q1rp を .miplib_cache に作る
C=/home/user/enomoto_solver/.miplib_cache; R=$(dirname $(readlink -f $0))
for p in $(python3 -c "import json;print(' '.join(sorted({j[0].split('__')[0] for j in json.load(open('$R/../frac_20261226/jobs_oq_t1.json'))})))"); do
  for v in "" __q1; do [ -s $C/$p${v:-__}rp.mps ] || nice -n 19 python3 -I $R/reorder_mps.py $C/$p$v.mps $C/$p${v:-__}rp.mps rp; done
done
