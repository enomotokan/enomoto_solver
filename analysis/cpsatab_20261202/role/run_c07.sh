#!/bin/bash
# comp07-2idx 4T・60 秒、HYBRID=elrapgtu + LCGGAP=s に NODEROLE {rt, rtc}、種 1〜3 × 2 回 (4T は回ごとに揺れるので 2 回)。c の 1 回を窓の秒にし、
# 潜りの中の LP にも期限を効かせ、合間の役の時間を根のカットの上限から除いた後 (GU3W の hybrid_20261202 33 節、親の依頼)
cd "$(dirname "$0")/../../.."
R=analysis/cpsatab_20261202/role
for rep in 1 2; do for sd in 1 2 3; do for a in rt rtc; do
  r=$(ENOMOTO_MIP_HYBRID=elrapgtu ENOMOTO_MIP_NODEROLE=$a ENOMOTO_MIP_LCGGAP=s ENOMOTO_T_MIP_SEED=$sd python scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/comp07-2idx.mps --time-limit 60 --threads 4 2>/dev/null | grep '^{')
  echo "{\"rep\":$rep,\"seed\":$sd,\"arm\":\"$a\",\"result\":$r}" >> $R/res_c07.jsonl
done; done; done
