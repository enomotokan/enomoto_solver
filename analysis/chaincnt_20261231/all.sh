#!/bin/bash
# A → B・F を続けて回す (背景で)。リポジトリの根から: bash analysis/chaincnt_20261231/all.sh
cd "$(dirname "$0")"; P=$(python3 -c "import json;d=json.load(open('pick.json'));print(*d['sel'],*d['chk_tour'],*d['chk_clq'])"); G=$(git rev-parse --absolute-git-dir)
printf 'pid %s\nwhat chaincnt A・B\n' $$ > "$G/measuring"
python3 arun.py 4 300 a.jsonl $P
CC_PART=lfx python3 brun.py 3 1e8 b.jsonl 30n20b8 neos-1456979 physiciansched6-2
python3 brun.py 4 1e8 b.jsonl $P
rm -f "$G/measuring"
