#!/bin/bash
# FIXHASH を入れた後の 1T の決定性の確かめ (HEAD5 の依頼 2026-12-23): 30n20b8・mas76・swath1 を 1T・種 2・300 秒で 2 回ずつ解き、ノード数を比べる。
# リポジトリの根から: bash analysis/det1tfg_20261222/fixhash/det1t.sh → det1t.jsonl (ログは det1t_logs/、コミットしない)
set -u
cd "$(dirname "$0")/../../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export PYTHONPATH=$PWD/python OPENBLAS_NUM_THREADS=1
D=analysis/det1tfg_20261222/fixhash; L=$D/det1t_logs; mkdir -p $L
for p in 30n20b8 mas76 swath1; do
  for r in 1 2; do
    ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=2 ENOMOTO_MIP_LOG=1 timeout 900 python3 scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$p.mps --time-limit 300 --threads 1 2> $L/${p}_r$r.err | grep '^{' | python3 -c "import json,sys; d=json.loads(sys.stdin.readline()); print(json.dumps({'problem':'$p','run':$r,'status':d['status'],'nodes':d['nodes'],'objective':d['objective'],'time':round(d['time'],2)}))" >> $D/det1t.jsonl
    tail -1 $D/det1t.jsonl
  done
done
