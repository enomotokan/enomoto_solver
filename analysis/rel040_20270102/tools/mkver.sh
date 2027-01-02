#!/bin/bash
# 公開の候補の作業木を作る: mkver.sh <名前> [nobuild]。picks.txt の 1 行目を土台に、残りの commit を順に cherry-pick する (/home/user/rel040/<名前>)。
# 土台にないファイルの分 (formup/merge.rs など) と analysis/ の競合は捨て、src・tests・python の本当の競合は止まる。最後に src と tests と python の中身のハッシュを出す (どの台でも同じになるはず)。
set -eu
v=$1; H=$(cd "$(dirname "$0")/.." && pwd); R=$(git -C "$H" rev-parse --show-toplevel); D=/home/user/rel040/$v; mkdir -p /home/user/rel040
M="$(git -C "$R" rev-parse --absolute-git-dir)/measuring"; if [ -f "$M" ] && kill -0 "$(sed -n 's/^pid //p' "$M")" 2>/dev/null; then echo "計測中なので作らない"; exit 1; fi
L="$H/picks_$v.txt"; [ -f "$L" ] || L="$H/picks.txt"  # 固定した版は picks_<名前>.txt
mapfile -t P < <(grep -v '^#' "$L" | awk 'NF{print $1}')
git -C "$R" cat-file -e "${P[0]}^{commit}" 2>/dev/null || git -C "$R" fetch -q --depth 1 origin "${P[0]}"
[ -d "$D" ] || git -C "$R" worktree add -q --detach "$D" "${P[0]}"; cd "$D"; git checkout -q --detach "${P[0]}"
for c in "${P[@]:1}"; do
  git cherry-pick "$c" > /dev/null 2>&1 && continue
  for f in $(git diff --name-only --diff-filter=U); do
    if ! git cat-file -e "HEAD:$f" 2>/dev/null; then git rm -q --cached "$f"; rm -f "$f"; echo "$c: 土台にない $f を除く"
    elif [[ $f == analysis/* ]]; then git checkout -q --ours "$f"; git add "$f"; echo "$c: 記録 $f は土台のまま"
    else echo "$c: $f が競合。止める"; exit 1; fi
  done
  git -c core.editor=true cherry-pick --continue > /dev/null
done
echo "$v: 中身 $(git ls-tree -r HEAD src tests python Cargo.toml Cargo.lock | sha1sum | cut -c1-12)"
[ "${2:-}" = nobuild ] && exit 0
cargo build --release > "../build_$v.log" 2>&1 || { tail -5 "../build_$v.log"; exit 1; }
cp target/release/lib_core.so "python/enomoto_solver/_core.$(python3 -c "import sysconfig; print(sysconfig.get_config_var('SOABI'))").so"; md5sum python/enomoto_solver/_core*.so
