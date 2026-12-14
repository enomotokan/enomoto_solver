#!/bin/bash
# 文字 b の下調べの続き (probe_b.sh の後): 30 秒で「ROWSYMH heuristic」の行が出なかった問題と残りを、120 秒で回す。
# 台の書ける量が足りないので、回す前に無かった 300 MB を超える問題のファイルは、回した後に消す。
# リポジトリの根から: bash analysis/rowsymh_20261210/probe_b2.sh → analysis/rowsymh_20261210/probe_b.jsonl に足す
set -u
export OPENBLAS_NUM_THREADS=1
cd "$(dirname "$0")/../.."
D=analysis/rowsymh_20261210
C=.miplib_cache
mapfile -t P < <(python3 -c "
import json
done=set()
for l in open('$D/probe_b.jsonl'):
    r=json.loads(l)
    if any('ROWSYMH heuristic' in k for k in r['keep']) or r['result'].get('status')=='optimal': done.add(r['problem'])
s=open('$D/spread16.txt').read().split()
w='atlanta-ip comp21-2idx highschool1-aigio irish-electricity map10 map16715-04 ns1952667 nursesched-medium-hint03 rail01'.split()
ps=json.load(open('analysis/primalset_20261211/problems.json'))
seen=[]
for p in s+w+ps:
    if p not in seen and p not in done: seen.append(p)
print('\n'.join(seen))")
for p in "${P[@]}"; do
  pre=0; [ -e $C/$p.mps ] && pre=1
  OUT=probe_b.jsonl TL=120 python3 $D/run2.py "$p:1:1:b"
  if [ $pre = 0 ] && [ -e $C/$p.mps ] && [ $(stat -c %s $C/$p.mps) -gt 300000000 ]; then rm -f $C/$p.mps; fi
  rm -f $D/logs/${p}_t1_s1_b_tl120.log
done
echo probe2-done
