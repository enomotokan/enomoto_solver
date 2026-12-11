#!/bin/bash
# A (ENOMOTO_MIP_PRELCG、既定は ARM=A) の fuzz 一式を、本当の 1T・4T で回す (thr/sitecustomize.py が Model.solve に threads を渡す)。
# 対称の fuzz (倍率 1・2、各 200 問)・fuzz_rcbig.py (500 問)・comboharm の fuzz.sh (7 本と cargo test) の順。
# リポジトリの根から: PYX=<ビルドした enomoto_solver の置き場> FUZZ_VENV=<venv> bash analysis/prelcg_20261206/fuzz_thr.sh <名前> > 出力
cd "$(dirname "$0")/../.."
export PYTHONPATH=$PWD/analysis/prelcg_20261206/thr:${PYX:?}
export PATH=${FUZZ_VENV:-$PWD/.venv}/bin:$PATH
ARM=${ARM:-A}
for th in 1 4; do
  export ENOMOTO_MIP_THREADS=$th
  for sc in 1 2; do
    echo "== fuzz_sym ($ARM, ${th}T, scale $sc)"
    ENOMOTO_MIP_PRELCG=$ARM python3 scripts/mip_fuzz_symmetric.py 200 0 $sc 2>/dev/null | grep "^seed\|^bad"
  done
  echo "== fuzz_rcbig ($ARM, ${th}T)"
  ENOMOTO_MIP_PRELCG=$ARM python3 analysis/prelcg_20261206/fuzz_rcbig.py 500 2>/dev/null | grep "^seed\|^bad"
  bash analysis/comboharm_20261124/fuzz.sh ${1}_t$th ENOMOTO_MIP_PRELCG=$ARM ENOMOTO_MIP_THREADS=$th
done
