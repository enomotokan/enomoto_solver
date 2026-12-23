#!/bin/bash
# v031cmp の 2 つの版の作業木を作って build する (計測の前に 1 回。計測中は回さない)。リポジトリの根から:
#   bash analysis/v031cmp_20261223/setup.sh
# - ../es_v031 = c515cc5d5a (PyPI の 0.3.1、origin/main)、../es_tip23 = run.py の TIP (今の先端) を detach で作る (あればそのまま使う)。
#   置き場は環境変数 WT_V031・WT_TIP で変えられる (run.py も同じ変数を読む)。
# - それぞれ cargo build --release し、target/release/lib_core.so を python/enomoto_solver/_core<EXT_SUFFIX> に写す
#   (pip install -e はしない。run.py が PYTHONPATH=<作業木>/python で読む)。
# - 計測中の印 (.git/measuring) があって pid が生きていれば止まる。drop_caches は使わない。
set -eu
cd "$(dirname "$0")/../.."
ROOT=$(pwd)
M="$(git rev-parse --absolute-git-dir)/measuring"
if [ -f "$M" ] && kill -0 "$(sed -n 's/^pid //p' "$M" | head -1)" 2>/dev/null; then
  echo "計測中 ($M) なので build しない"; exit 1
fi
V031=$(python3 -c "import sys; sys.path.insert(0, 'analysis/v031cmp_20261223'); import cfg; print(cfg.V031)")
TIP=$(python3 -c "import sys; sys.path.insert(0, 'analysis/v031cmp_20261223'); import cfg; print(cfg.TIP)")
EXT=$(python3 -c "import sysconfig; print(sysconfig.get_config_var('EXT_SUFFIX'))")
git fetch -q origin main ccr-1beed81b-ex0uhq || true
for pair in "${WT_V031:-$(dirname "$ROOT")/es_v031}:$V031" "${WT_TIP:-$(dirname "$ROOT")/es_tip23}:$TIP"; do
  W=${pair%%:*}; C=${pair#*:}
  if [ ! -d "$W" ]; then git worktree add -q --detach "$W" "$C"; fi
  H=$(git -C "$W" rev-parse HEAD)
  [ "$H" = "$C" ] || { echo "$W の版が $H で $C でない (git -C $W checkout --detach $C で合わせる)"; exit 1; }
  git -C "$W" diff --quiet HEAD -- src python Cargo.toml Cargo.lock pyproject.toml || { echo "$W に変更がある"; exit 1; }
  echo "== $W ($C) を build"
  (cd "$W" && cargo build --release 2>&1 | tail -1)
  cp "$W/target/release/lib_core.so" "$W/python/enomoto_solver/_core$EXT"
  (cd / && PYTHONPATH="$W/python" python3 -c "import enomoto_solver as e; print('  読む:', e.__file__)")
done
echo "setup: OK"
