#!/bin/bash
# eil33-2 4T の二分探索を回す (slowrest、HEAD5 2026-12-22)。リポジトリの根から:
#   bash analysis/v031cmp_20261221/slowrest/bisloop4.sh
# - 良い側: 81a4496e24 (0.3.0 の作業ブランチ、slow7 と同じ。v031 は先端の祖先でない)。悪い側: 先端 938a27741c。
# - ../es_bis で git bisect を回し、各版を bis4.py で build して 4T・種 1〜4 で解く。
# - 判定: 種 1〜4 のノード数の幾何平均が 4000 未満なら good (この台で v031 は 1965・1759・1984・5560 (幾何平均 2500)、
#   先端は 5046・7839・9672・8103 など (幾何平均 7000 前後))。4T は時間のばらつきが大きいので、ノード数で分ける。
# - 止めても、bis4.jsonl にある版は計り直さない (bis4.py が飛ばす)。drop_caches は使わない。
set -eu
cd "$(dirname "$0")/../../.."
ROOT=$(pwd); W=$(dirname "$ROOT")/es_bis
B=analysis/v031cmp_20261221/slowrest/bis4.py
J=analysis/v031cmp_20261221/slowrest/bis4.jsonl
GOOD=81a4496e24; BAD=938a27741c
judge() {  # $1 = 版 → good / bad
  python3 - "$1" "$J" <<'EOF'
import json, math, sys
c, j = sys.argv[1], sys.argv[2]
n = [json.loads(l)["result"]["nodes"] for l in open(j) if json.loads(l)["commit"] == c and json.loads(l)["tag"] == "" and json.loads(l)["problem"] == "eil33-2" and json.loads(l)["threads"] == 4 and not json.loads(l).get("patch")]
assert len(n) == 4, (c, n)
g = math.exp(sum(math.log(x + 1) for x in n) / len(n))
print("good" if g < 4000 else "bad")
EOF
}
G=$(git rev-parse $GOOD); python3 $B $G
[ "$(judge $G)" = good ] || { echo "良い側の端 $GOOD が good でない"; exit 1; }
cd "$W"
git bisect reset >/dev/null 2>&1 || true
git bisect start $BAD $G -- src Cargo.toml >/dev/null
while :; do
  C=$(git rev-parse HEAD)
  (cd "$ROOT" && python3 $B $C)
  V=$(cd "$ROOT" && judge $C)
  echo "== $C $V"
  O=$(git bisect $V)
  echo "$O" | head -1
  if echo "$O" | grep -q "is the first bad commit"; then echo "$O" | sed -n 1,12p; break; fi
done
git bisect log > "$ROOT/analysis/v031cmp_20261221/slowrest/bis4.log"
git bisect reset >/dev/null
