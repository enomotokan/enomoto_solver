#!/bin/bash
# SYM_UNION=3 (軌道をつなぐ生成元だけを足す) を、UNION が生成元を変える問題 (scan_union_SYM_UNION=3.jsonl で added > 0) と
# neos-1324574 で、既定と種 1〜3 ずつ同じ台で続けて解く (4T・300 秒)。
# リポジトリの根から: bash analysis/slow_coll_20261219/symfix/unslow/seeds3.sh  (済んだ組は飛ばす)、結果は seeds3.jsonl
cd "$(dirname "$0")/../../../.."
D=analysis/slow_coll_20261219/symfix/unslow; mkdir -p $D/logs
V=$(git rev-parse --short HEAD)+u3
for s in 1 2 3; do for p in neos-1324574 neos-780889 ex9 nu120-pr12 neos-2746589-doon neos-2669500-cust neos-5093327-huahum; do for a in def u3; do
  n=${p}_${a}_s$s
  grep -q "\"run\": \"$n\"" $D/seeds3.jsonl 2>/dev/null && continue
  x=""; [ $a = u3 ] && x=ENOMOTO_MIP_SYM_UNION=3
  r=$(SEED=$s python3 $D/../abx/tsrun3.py $PWD $PWD/.miplib_cache/$p.mps 4 300 $D/logs/$n.log $x)
  echo "{\"run\": \"$n\", \"problem\": \"$p\", \"arm\": \"$a\", \"seed\": $s, \"commit\": \"$V\", \"r\": $r}" >> $D/seeds3.jsonl
done; done; done
echo ALLDONE
