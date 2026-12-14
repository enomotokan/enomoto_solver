#!/bin/bash
# 計測中でなければ cargo build --release と pip install -e . をする (HEAD5 の依頼 2026-12-14、analysis/rel240e_prep_20261214)。
# リポジトリの根から: bash scripts/build_checked.sh。計測中の印 (<git dir>/measuring、置いたプロセスが生きている) があれば何もせずに止まる。
set -u
cd "$(dirname "$0")/.."
M="$(git rev-parse --git-dir)/measuring"
if [ -f "$M" ]; then
  mpid=$(sed -n 's/^pid //p' "$M")
  if [ -n "$mpid" ] && kill -0 "$mpid" 2>/dev/null; then
    echo "build_checked: 計測中 (印 $M、pid $mpid: $(sed -n 's/^what //p' "$M")) なのでビルドしない"
    exit 1
  fi
fi
cargo build --release 2>&1 | tail -1 && pip install -q -e . 2>&1 | grep -v "^WARNING" | tail -1
