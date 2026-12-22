#!/bin/bash
# A+B と TREEROWS=abc の既定化をマージした先端 (555a028152) の既定の fuzz 一式 (analysis/slow240e_20261219/fuzz_def.sh) を 1T・4T で。HEAD5 の依頼。済んだ T は飛ばす
# リポジトリの根から: bash analysis/slow_coll_20261219/treerows/defcheck_merged/run.sh (ES_PY に先端のビルドの python 置き場)
set -u
cd "$(dirname "$0")/../../../.."
D=analysis/slow_coll_20261219/treerows/defcheck_merged
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
export PYTHONPATH=${ES_PY:-/home/user/enomoto_solver/python}
GD=$(git rev-parse --git-dir); printf "pid %s\nwhat treerows defcheck merged\n" $$ > "$GD/measuring"
for t in 1 4; do grep -q "^bad\|^done" <(awk "/^== objrat_t$t/{f=1;next} f" $D/fuzz_t$t.out 2>/dev/null) && continue
  T=$t L=$D/logs bash analysis/slow240e_20261219/fuzz_def.sh > $D/fuzz_t$t.out 2>&1; done
rm -f "$GD/measuring"
echo merged-done
