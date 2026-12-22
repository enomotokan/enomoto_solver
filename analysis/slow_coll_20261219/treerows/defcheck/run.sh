#!/bin/bash
# TREEROWS の既定化 (abc、2026-12-21) の確かめ: check_default と既定の fuzz 一式 (analysis/slow240e_20261219/fuzz_def.sh) を 1T・4T で。済んだものは飛ばす
# リポジトリの根から: bash analysis/slow_coll_20261219/treerows/defcheck/run.sh (ES_PY に既定化した版のビルドの python 置き場)
set -u
cd "$(dirname "$0")/../../../.."
D=analysis/slow_coll_20261219/treerows/defcheck
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export PYTHONPATH=${ES_PY:-/home/user/enomoto_solver/python}
GD=$(git rev-parse --git-dir); printf "pid %s\nwhat treerows defcheck\n" $$ > "$GD/measuring"
[ -s $D/check_default.out ] || python3 analysis/protoscreen_20261124/check_default.py > $D/check_default.out 2>&1
for t in 1 4; do grep -q "^== rowcost_t$t" $D/fuzz_t$t.out 2>/dev/null && grep -A3 "^== rowcost_t$t" $D/fuzz_t$t.out | grep -q "^bad" && continue
  T=$t L=$D/logs bash analysis/slow240e_20261219/fuzz_def.sh > $D/fuzz_t$t.out 2>&1; done
rm -f "$GD/measuring"
echo defcheck-done
