#!/bin/bash
# 試作 ENOMOTO_MIP_SMS の前後比べ (neos-3046615-murg、1T/4T、種 1)。リポジトリの根から: bash analysis/deep_murg_20261203/run_sms.sh 秒
set -u
cd "$(dirname "$0")/../.."
TL=${1:-300}
M=.miplib_cache/neos-3046615-murg.mps
L=analysis/deep_murg_20261203/logs
for v in ${VARS:-p q pq}; do for th in 1 4; do
  env -i PATH="$PATH" HOME="$HOME" ENOMOTO_MIP_SMS=$v ENOMOTO_MIP_THREADS=$th ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_LOG=1 \
    python scripts/run_miplib_benchmark.py --worker-ours $M --time-limit $TL --threads $th > $L/sms_${v}_t$th.json 2> $L/sms_${v}_t$th.log
  python -c "import json;r=json.loads(open('$L/sms_${v}_t$th.json').read().splitlines()[-1]);print('$v','${th}T',r['status'],round(r['time'],1),r['objective'],round(r['bound'],2),r['nodes'],round(r.get('root_bound',0),1))"
done; done
