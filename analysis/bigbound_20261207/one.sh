#!/bin/bash
# 1 つの種を、与えた環境変数で回して結果の行だけを出す: bash analysis/bigbound_20261207/one.sh 種 [ENOMOTO_…=値 ...]
cd "$(dirname "$0")/../.."
s=$1; shift
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
env ENOMOTO_MIP_REL_GAP=1e-9 ENOMOTO_MIP_THREADS=1 "$@" timeout 300 python analysis/prelcg_20261206/fuzz_rcbig.py 1 $s big 2>/dev/null | grep -E "^seed|^bad" | tr '\n' ' '; echo
