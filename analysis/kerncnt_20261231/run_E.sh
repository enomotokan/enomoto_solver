#!/bin/bash
# 数える 2: 数え上げの 32 問と、核のベクトルがある問題 (s.jsonl) を、既定 300 秒 (1T) + 終わりの解から数える。4 本並べ。済んだ問題は飛ばす
cd "$(dirname "$0")"; G=$(git rev-parse --absolute-git-dir); printf 'pid %s\nwhat kerncnt E\n' $$ > "$G/measuring"; trap 'rm -f "$G/measuring"' EXIT
P=$(python3 -c "
import json; A=json.load(open('../fjeject_20261231/probs.json'))['a']; print(*A, *sorted({r['p'] for r in map(json.loads,open('s.jsonl')) if r['kind']=='kern' and r['uniq']}-set(A)))")
CC_DIAG=/home/user/es_cc/kern python3 krun.py 4 E 1500 e.jsonl $P
