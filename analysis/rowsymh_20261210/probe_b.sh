#!/bin/bash
# 文字 b の計測の前の下調べ: 候補の問題を ROWSYMH=b・1T・30 秒で回し、「ROWSYMH heuristic」の行 (付いて動く列のある塊の数) を集める。
# リポジトリの根から: bash analysis/rowsymh_20261210/probe_b.sh → analysis/rowsymh_20261210/probe_b.jsonl
set -u
export OPENBLAS_NUM_THREADS=1
cd "$(dirname "$0")/../.."
D=analysis/rowsymh_20261210
mapfile -t P < <(python3 -c "
import json
s=open('$D/spread16.txt').read().split()
w='atlanta-ip comp21-2idx highschool1-aigio irish-electricity map10 map16715-04 ns1952667 nursesched-medium-hint03 rail01'.split()
ps=json.load(open('analysis/primalset_20261211/problems.json'))
seen=[]
for p in s+w+ps:
    if p not in seen: seen.append(p)
print('\n'.join(seen))")
a=()
for p in "${P[@]}"; do a+=("$p:1:1:b"); done
OUT=probe_b.jsonl TL=30 python3 $D/run2.py "${a[@]}"
