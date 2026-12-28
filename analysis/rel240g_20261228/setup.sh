#!/bin/bash
# 計測の版 (cfg.BUILD) を、本体の隣の専用の作業木 es_rel240g に取り出してビルドする。計測中は呼ばない。リポジトリの根から: bash analysis/rel240g_20261228/setup.sh
set -eu
cd "$(dirname "$0")"; B=$(python3 -B -c "import cfg; print(cfg.BUILD)"); R=$(git rev-parse --show-toplevel); S=${REL_SRC:-$(dirname "$R")/es_rel240g}
M="$(git rev-parse --absolute-git-dir)/measuring"; if [ -f "$M" ] && kill -0 "$(sed -n 's/^pid //p' "$M")" 2>/dev/null; then echo "計測中なのでビルドしない"; exit 1; fi
if [ -d "$S" ]; then git -C "$S" checkout -q --detach "$B"; else git worktree add -q --detach "$S" "$B"; fi
cd "$S"; cargo build --release 2>&1 | tail -1
cp target/release/lib_core.so "python/enomoto_solver/_core.$(python3 -c "import sysconfig; print(sysconfig.get_config_var('SOABI'))").so"
PYTHONPATH="$S/python" bash scripts/preflight.sh
