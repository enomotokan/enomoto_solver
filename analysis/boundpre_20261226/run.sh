#!/bin/bash
# 192 問 (WIDECOEF の表) と P58 の残りの数え: bash run.sh <作業木>。結果 res.jsonl、続きから回る。走る間は計測中の印を置く
cd "$(dirname "$0")"; M=$(git rev-parse --absolute-git-dir)/measuring
printf 'pid %s\nwhat boundpre res.jsonl\nstart %s\n' $$ "$(date '+%F %T')" > "$M"; trap 'grep -q "^pid $$\$" "$M" 2>/dev/null && rm -f "$M"' EXIT
BP_U=lu.json python3 pre.py "$1" res.jsonl 3
