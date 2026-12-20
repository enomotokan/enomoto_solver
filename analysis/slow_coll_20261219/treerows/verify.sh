#!/bin/bash
# TREEROWS の確かめ: check_default (切ったとき・ab) と fuzz 1T・4T (ab) を TREEROWS 入りのビルド (ES_PY) で順に回す。
# リポジトリの根から: bash analysis/slow_coll_20261219/treerows/verify.sh
set -u
cd "$(dirname "$0")/../../.."
D=analysis/slow_coll_20261219/treerows
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export PYTHONPATH=${ES_PY:-/home/user/es_slow/python}
GD=$(git rev-parse --git-dir); printf "pid %s\nwhat slow_coll treerows verify\n" $$ > "$GD/measuring"
[ -s $D/check_default_off.out ] || python3 analysis/protoscreen_20261124/check_default.py > $D/check_default_off.out 2>&1
[ -s $D/check_default_ab.out ] || python3 analysis/protoscreen_20261124/check_default.py ENOMOTO_MIP_TREEROWS=ab > $D/check_default_ab.out 2>&1
grep -q all-done $D/fuzz_ab.out 2>/dev/null || bash $D/fuzz_ab.sh >> $D/fuzz_ab.out 2>&1
rm -f "$GD/measuring"
echo verify-done
