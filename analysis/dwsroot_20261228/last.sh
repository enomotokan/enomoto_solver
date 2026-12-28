#!/bin/bash
# dws008-01 の HiGHS の根: 並び 5 通りで、最後の根の分離の LP (カット入り) と種類の印を書く。bash last.sh <hd5> <並べ替えの置き場> <出力>
H=$1; P=$2; O=$3; cd "$(dirname "$0")"; mkdir -p logs; ME=$(git rev-parse --git-dir)/measuring; printf "pid %s\nwhat dwsroot last\n" $$ > $ME
for q in 0 1 2 3 4; do echo $q; done | xargs -P 3 -I{} bash -c "HSEP_LOG=1 HSEP_LAST=1 HSEP_LPDUMP_MAX=1 HSEP_LPDUMP=$O/q{} timeout 300 $H $P/dws008-01_q{}.mps time_limit=150 mip_max_nodes=1 mip_allow_restart=false > logs/h_q{}.log 2>&1"
for q in 0 1 2 3 4; do grep "HSEP round" logs/h_q$q.log | tail -1 | cut -c1-130; gzip -f logs/h_q$q.log; done; rm -f $ME
