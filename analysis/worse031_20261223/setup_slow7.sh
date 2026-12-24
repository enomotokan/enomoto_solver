#!/bin/bash
# slow7 (README 7 節) の 2 つの版の作業木を作って build する。計測中は回さない。リポジトリの根から:
#   bash analysis/worse031_20261223/setup_slow7.sh v031 | tip
# v031 = c515cc5d5a (0.3.1、origin/main) を ../es_v031 に、tip = slow7_tip.txt の版を ../es_tip7 に、detach の作業木で作る。
set -eu
cd "$(dirname "$0")/../.."
ROOT=$(pwd)
case "$1" in
  v031) W=$(dirname "$ROOT")/es_v031; C=c515cc5d5a4a0518647b63001972eaa18dd02512; git fetch -q origin main ;;
  tip) W=$(dirname "$ROOT")/es_tip7; C=$(git rev-parse "$(cat analysis/worse031_20261223/slow7_tip.txt)^{commit}") ;;
  *) echo "v031 か tip"; exit 1 ;;
esac
EXT=$(python3 -c "import sysconfig; print(sysconfig.get_config_var('EXT_SUFFIX'))")
[ -d "$W" ] || git worktree add -q --detach "$W" "$C"
[ "$(git -C "$W" rev-parse HEAD)" = "$C" ] || { echo "$W の版が $C でない"; exit 1; }
git -C "$W" diff --quiet HEAD -- src python Cargo.toml Cargo.lock pyproject.toml || { echo "$W に変更がある"; exit 1; }
(cd "$W" && cargo build --release 2>&1 | tail -1)
cp "$W/target/release/lib_core.so" "$W/python/enomoto_solver/_core$EXT"
(cd / && PYTHONPATH="$W/python" python3 -c "import enomoto_solver as e, enomoto_solver.benchmark_highs; print('読む:', e.__file__)")
echo "setup $1: OK ($C)"
