#!/bin/bash
# 位置の行の重なりの直しの確かめ: timtab1・murg を既定 (SMS=p) の 1T・4T で解き、SMS の行と再スタートと根の LP の行数を見る。
# リポジトリの根から: bash analysis/deep_murg_20261203/run_dup.sh 秒
set -u
cd "$(dirname "$0")/../.."
TL=${1:-120}
L=analysis/deep_murg_20261203/logs
for p in timtab1 neos-3046615-murg; do for th in 1 4; do
  env -i PATH="$PATH" HOME="$HOME" ENOMOTO_MIP_THREADS=$th ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_LOG=1 \
    python scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$p.mps --time-limit $TL --threads $th > $L/dup_${p}_t$th.json 2> $L/dup_${p}_t$th.log
  echo "== $p ${th}T: $(tail -1 $L/dup_${p}_t$th.json | python -c "import sys,json;r=json.loads(sys.stdin.read());print(r['status'],round(r['time'],1),r['objective'],r['nodes'])")"
  grep -E "SMS:|MIP: restart [0-9]+ \(|root LP size" $L/dup_${p}_t$th.log | head -8
done; done
