#!/bin/bash
# nu25-pr12 の誤答 (13 節) の見張り: ENOMOTO_MIP_PRELCG=A で 1T 種 1〜12・4T 種 1〜4 を 60 秒で解き、最適値 53905 と比べる
# リポジトリの根から: bash analysis/prelcg_20261206/check_nu25.sh  (PY で python を選べる)
cd "$(dirname "$0")/../.."
PY=${PY:-python3}; bad=0
for tt in "1 1 2 3 4 5 6 7 8 9 10 11 12" "4 1 2 3 4"; do
  set -- $tt; th=$1; shift
  for s in "$@"; do
    o=$(env ENOMOTO_MIP_PRELCG=${ARM:-A} ENOMOTO_MIP_THREADS=$th ENOMOTO_T_MIP_SEED=$s timeout 300 $PY scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/nu25-pr12.mps --time-limit 60 --threads $th 2>/dev/null | tail -1 | $PY -c 'import json,sys;r=json.load(sys.stdin);print(r["status"],r["objective"])')
    case "$o" in "optimal 53905.0") ;; *) bad=$((bad+1)); echo "${th}T seed $s: $o";; esac
  done
done
echo "nu25-pr12: wrong $bad of 16"
