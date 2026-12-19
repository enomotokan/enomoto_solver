#!/bin/bash
# fuzz_eqlit の 1 本だけを回して fuzz_eqlit.out に足す (コンテナの再起動に備えて 1 本ずつ回す。リポジトリの根から)
# bash analysis/eqlit_20261209/fuzz_one.sh <PRELCG の値> <EQLIT の値 (空なら EQLIT なし)> <スレッド数>
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
pre=$1; eq=$2; t=$3
if [ -n "$eq" ]; then
  echo "== fuzz_eqlit PRELCG=$pre EQLIT=$eq t$t" >> ${OUTF:-analysis/eqlit_20261209/fuzz_eqlit.out}
  ENOMOTO_MIP_PRELCG=$pre ENOMOTO_MIP_EQLIT=$eq ENOMOTO_MIP_THREADS=$t python3 analysis/eqlit_20261209/fuzz_eqlit.py ${N:-300} ${S:-0} >> ${OUTF:-analysis/eqlit_20261209/fuzz_eqlit.out} 2>&1
else
  echo "== fuzz_eqlit PRELCG=$pre (EQLIT なし) t$t" >> ${OUTF:-analysis/eqlit_20261209/fuzz_eqlit.out}
  ENOMOTO_MIP_PRELCG=$pre ENOMOTO_MIP_THREADS=$t python3 analysis/eqlit_20261209/fuzz_eqlit.py ${N:-300} ${S:-0} >> ${OUTF:-analysis/eqlit_20261209/fuzz_eqlit.out} 2>&1
fi
