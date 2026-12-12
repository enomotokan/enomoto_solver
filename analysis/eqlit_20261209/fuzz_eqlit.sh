#!/bin/bash
# EQLIT の fuzz 一式 (リポジトリの根から: bash analysis/eqlit_20261209/fuzz_eqlit.sh)。
# ENOMOTO_* を全部外してから、PRELCG=A (基準の形) と PRELCG=AR (前処理へ返す比べ用の前の形) に EQLIT=1 を足して、本当の 1T・4T で回す。
# AR は EQLIT なしでも回す (AR だけで出る誤答の数を並べるため)。
set -u
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
for pre in A AR; do
  for t in 1 4; do
    echo "== fuzz_eqlit PRELCG=$pre EQLIT=1 t$t"
    ENOMOTO_MIP_PRELCG=$pre ENOMOTO_MIP_EQLIT=1 ENOMOTO_MIP_THREADS=$t python3 analysis/eqlit_20261209/fuzz_eqlit.py ${N:-300} ${S:-0}
  done
done
for t in 1 4; do
  echo "== fuzz_eqlit PRELCG=AR (EQLIT なし) t$t"
  ENOMOTO_MIP_PRELCG=AR ENOMOTO_MIP_THREADS=$t python3 analysis/eqlit_20261209/fuzz_eqlit.py ${N:-300} ${S:-0}
done
