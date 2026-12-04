#!/bin/bash
# ENOMOTO_MIP_LOCALCUT の前後比べ: 5 問を 1T・種 1・秒数 TL で、既定 (def) と局所カット (lc) を交互に回す。リポジトリの根から: bash analysis/localcut_20261204/ab.sh 秒 [問題...]
set -u
cd "$(dirname "$0")/../.."
TL=${1:-60}; shift || true
PROBS=${*:-gen-ip002 icir97_tension csched007 milo-v12-6-r2-40-1 lotsize}
L=analysis/localcut_20261204/logs
for p in $PROBS; do for c in def lc; do
  ev=""; [ $c = lc ] && ev="ENOMOTO_MIP_LOCALCUT=1"
  env -i PATH="$PATH" HOME="$HOME" $ev ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_LOG=1 \
    python scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$p.mps --time-limit $TL --threads 1 > $L/${p}_${c}.json 2> $L/${p}_${c}.log
  r=$(tail -1 $L/${p}_${c}.json | python -c "import sys,json;r=json.loads(sys.stdin.read());print(r['status'],round(r['time'],1),r['objective'],round(r['bound'],4),r['nodes'])")
  echo "$p $c $r | $(grep -h 'LOCALCUT:' $L/${p}_${c}.log | tail -1)"
done; done
