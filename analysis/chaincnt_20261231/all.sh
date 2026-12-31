#!/bin/bash
# B・F・G を当たりの見込みの順に続けて回す (背景で。A は arun.py を先に)。リポジトリの根から: bash analysis/chaincnt_20261231/all.sh
cd "$(dirname "$0")"; P=$(python3 -c "import json;d=json.load(open('pick.json'));print(*d['sel'],*d['chk_tour'],*d['chk_clq'])"); G=$(git rev-parse --absolute-git-dir); F="30n20b8 neos-1456979 physiciansched6-2"
printf 'pid %s\nwhat chaincnt B\n' $$ > "$G/measuring"
CC_PART=h python3 brun.py 4 1e8 f3.jsonl $F $P
CC_PART=g python3 brun.py 4 1e8 g.jsonl $F $P
CC_PART=l python3 brun.py 4 1e8 b.jsonl $P
CC_PART=fx python3 brun.py 3 1e8 f.jsonl $F
CC_PART=f python3 brun.py 4 1e8 f.jsonl $P
rm -f "$G/measuring"
