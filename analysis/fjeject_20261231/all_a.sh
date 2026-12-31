#!/bin/bash
# (a): 数え上げの 32 問、1T・300 秒、種 11・12、d1・e・d2 を交互、4 本並べ (最大 4 時間)。済んだ走は飛ばすので、止まったら同じ呼び方で続ける
cd "$(dirname "$0")"; G=$(git rev-parse --absolute-git-dir); printf 'pid %s\nwhat fjeject a\n' $$ > "$G/measuring"; trap 'rm -f "$G/measuring"' EXIT
python3 run.py 4 1 300 11,12 d1,e,d2 a.jsonl a
