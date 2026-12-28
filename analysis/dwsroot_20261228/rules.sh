#!/bin/bash
# HiGHS の前処理の規則を 1 つずつ切って、dws008-01 の根の最後の LP 値を並び 5 通りで: bash rules.sh <hd5> <並べ替えの置き場> 規則の番号 …  (n = どれも切らない)
: ${QS:=0 1 2 3 4}; export H=$1 P=$2; shift 2; cd "$(dirname "$0")"; mkdir -p logs; ME=$(git rev-parse --git-dir)/measuring; printf "pid %s\nwhat dwsroot rules\n" $$ > $ME
one() { k=$1; q=$2; b=0; [ $k != n ] && b=$((1<<k)); o=logs/r_${k}_q$q.log; [ -s $o.gz ] || { HSEP_LOG=1 timeout 300 $H $P/dws008-01_q$q.mps time_limit=100 mip_max_nodes=1 mip_allow_restart=false presolve_rule_off=$b > $o 2>&1; gzip -f $o; }; }; export -f one
for k in "$@"; do for q in $QS; do echo $k $q; done; done | xargs -P 3 -L 1 bash -c 'one $0 $1'
for k in "$@"; do echo "規則 $k $(for q in $QS; do zcat logs/r_${k}_q$q.log.gz | grep 'HSEP round' | tail -1 | awk '{print $6}'; done | awk '{s+=$1;printf "%.0f ",$1} END{printf "平均 %.0f",s/NR}')"; done; rm -f $ME
