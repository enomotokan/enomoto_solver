#!/bin/bash
# 30n20b8 1T の二分探索を回す (HEAD5 2026-12-21)。リポジトリの根から:
#   bash analysis/v031cmp_20261221/slow7/bisloop.sh
# - 良い側: 81a4496e24 (0.3.0 の作業ブランチ。v031 = これ + panic の直し 3953660ad0。v031 は先端の祖先でないため)。悪い側: 先端 de6edc1eb6。
# - ../es_bis で git bisect を回し、各版を bis.py で build して種 1・2 で解く。
# - 判定: 種 1・2 の時間の合計が 225 秒未満なら good (この台で v031 は 60.6+91.1=152 秒、先端は 300〜365 秒)。
# - 止めても、bis.jsonl にある版は計り直さない (bis.py が飛ばす)。drop_caches は使わない。
set -eu
cd "$(dirname "$0")/../../.."
ROOT=$(pwd); W=$(dirname "$ROOT")/es_bis
B=analysis/v031cmp_20261221/slow7/bis.py
J=analysis/v031cmp_20261221/slow7/bis.jsonl
GOOD=81a4496e24; BAD=de6edc1eb6
judge() {  # $1 = 版 → good / bad
  python3 - "$1" "$J" <<'EOF'
import json, sys
c, j = sys.argv[1], sys.argv[2]
t = [json.loads(l)["result"]["time"] for l in open(j) if json.loads(l)["commit"] == c and json.loads(l)["tag"] == "" and json.loads(l)["problem"] == "30n20b8" and not json.loads(l).get("patch")]
assert len(t) == 2, (c, t)
print("good" if sum(t) < 225 else "bad")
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
git bisect log > "$ROOT/analysis/v031cmp_20261221/slow7/bis.log"
git bisect reset >/dev/null
