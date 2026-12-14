#!/bin/bash
# ページキャッシュを大きくした子 cgroup の中で 問題 (既定 nw04) を 4T で解き、MEMCAP の上限と止まり方を見る。
# 使い方: bash demo.sh <ラベル> [上限 GB=4] [詰めるキャッシュ MB=3300] [問題=nw04] [時間上限 秒=120]
# 子 cgroup (v1) を今の cgroup の下に作り、上限を付け、大きな mps をいったんキャッシュから追い出してから
# その cgroup の中で読み直す (読み直した分のキャッシュはその cgroup に付き、一度だけ読んだので inactive_file に入る)。
set -u
lab=$1; gb=${2:-4}; fill=${3:-3300}; prob=${4:-nw04}; tl=${5:-120}
cd "$(dirname "$0")/../.."
P=$(grep -E '^[0-9]+:memory:' /proc/self/cgroup | cut -d: -f3)
base=/sys/fs/cgroup/memory$P
case "$base" in */demo) base=${base%/demo};; esac
d=$base/demo
mkdir -p "$d"
echo $((gb*1024*1024*1024)) > "$d/memory.limit_in_bytes"
echo $$ > "$d/cgroup.procs"
files=$(ls -S .miplib_cache/*.mps | grep -v "/$prob.mps" | python3 -c "
import sys,os
tot=0;out=[]
for f in sys.stdin.read().split():
    s=os.path.getsize(f)
    if tot+s>$fill*2**20: continue
    tot+=s; out.append(f)
print(' '.join(out))")
python3 -c "
import os,sys
for f in sys.argv[1:]:
    fd=os.open(f,os.O_RDONLY); os.fsync(fd) if False else None; os.posix_fadvise(fd,0,0,os.POSIX_FADV_DONTNEED); os.close(fd)" $files
cat $files > /dev/null
show() { echo "[$1] limit $(( $(cat $d/memory.limit_in_bytes)/2**20 )) MB usage $(( $(cat $d/memory.usage_in_bytes)/2**20 )) MB" \
  "$(grep -E '^(total_cache|total_rss|total_inactive_file|total_active_file) ' $d/memory.stat | awk '{printf "%s %d MB  ", $1, $2/2^20}')"; }
show "$lab 解く前"
log=analysis/memcap_cache_20261214/demo_$lab.log
python scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$prob.mps --time-limit $tl --threads 4 > analysis/memcap_cache_20261214/demo_$lab.out 2> $log
echo "rc $?"
show "$lab 解いた後"
grep -E 'MEMCAP' $log | head -5
python3 -c "
import json,sys
t=open('analysis/memcap_cache_20261214/demo_$lab.out').read()
i=t.rfind('{'); 
for l in t.splitlines():
    l=l.strip()
    if l.startswith('{'):
        try: r=json.loads(l); print('status',r.get('status'),'obj',r.get('objective'),'time',r.get('time'))
        except Exception as e: pass
"
