#!/bin/bash
# 計測の版 (cfg.BUILDS) を、本体の隣の専用の作業木 (cfg.DIRS) に取り出してビルドする。計測中は呼ばない。リポジトリの根から: bash analysis/rel240g_20261228/setup.sh [4 (既定) | 1 | mem]
# mem: 4T の版に、使えるメモリの見積もりの直し (1ee70be6fa の src の分) だけを載せた版。commit の名前と日時を固定するので、どの台でも同じハッシュになる
set -eu
cd "$(dirname "$0")"; A=${1:-4}; [ "$A" = mem ] && Q="'mem'" || Q=$A; B=$(python3 -B -c "import cfg; print(cfg.BUILDS[$Q])"); R=$(git rev-parse --show-toplevel); S=${REL_SRC:-$(dirname "$R")/$(python3 -B -c "import cfg; print(cfg.DIRS[$Q])")}
M="$(git rev-parse --absolute-git-dir)/measuring"; if [ -f "$M" ] && kill -0 "$(sed -n 's/^pid //p' "$M")" 2>/dev/null; then echo "計測中なのでビルドしない"; exit 1; fi
if [ "$A" = mem ]; then
  [ -d "$S" ] || git worktree add -q --detach "$S" "$(python3 -B -c "import cfg; print(cfg.BUILDS[4])")"
  if [ "$(git -C "$S" rev-parse HEAD)" != "$B" ]; then
    git -C "$S" checkout -q --detach "$(python3 -B -c "import cfg; print(cfg.BUILDS[4])")"; git diff 1ee70be6fa^ 1ee70be6fa -- "$R/src" | git -C "$S" apply --index -
    GIT_AUTHOR_NAME=rel240g GIT_AUTHOR_EMAIL=rel240g@localhost GIT_AUTHOR_DATE="2026-12-28T00:00:00Z" GIT_COMMITTER_NAME=rel240g GIT_COMMITTER_EMAIL=rel240g@localhost GIT_COMMITTER_DATE="2026-12-28T00:00:00Z" git -C "$S" -c commit.gpgsign=false commit -q --no-verify -m "rel240g: 使えるメモリの見積もりの直しだけを載せた版"
    [ "$(git -C "$S" rev-parse HEAD)" = "$B" ] || { echo "mem の版のハッシュが cfg と違う: $(git -C "$S" rev-parse HEAD)"; exit 1; }
  fi
elif [ -d "$S" ]; then git -C "$S" checkout -q --detach "$B"; else git worktree add -q --detach "$S" "$B"; fi
cd "$S"; cargo build --release 2>&1 | tail -1
cp target/release/lib_core.so "python/enomoto_solver/_core.$(python3 -c "import sysconfig; print(sysconfig.get_config_var('SOABI'))").so"
PYTHONPATH="$S/python" bash scripts/preflight.sh
