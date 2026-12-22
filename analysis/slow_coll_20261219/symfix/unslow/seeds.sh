#!/bin/bash
# SYM_UNION で遅くなった 2 問 (4T) を、既定と UNION=1 で種 1〜3 ずつ同じ台で続けて解く。
# リポジトリの根から: bash analysis/slow_coll_20261219/symfix/unslow/seeds.sh  (済んだ組は飛ばす)
# ログは analysis/slow_coll_20261219/symfix/unslow/logs/ (tar にしてからコミット)、結果は seeds.jsonl。
cd "$(dirname "$0")/../../../.."
D=analysis/slow_coll_20261219/symfix/unslow; mkdir -p $D/logs
V=$(git rev-parse --short HEAD)
for s in 1 2 3; do for p in neos-503737 neos-1324574; do for a in def un; do
  n=${p}_${a}_s$s
  grep -q "\"run\": \"$n\"" $D/seeds.jsonl 2>/dev/null && continue
  x=""; [ $a = un ] && x=ENOMOTO_MIP_SYM_UNION=1
  r=$(SEED=$s python3 $D/../abx/tsrun3.py $PWD $PWD/.miplib_cache/$p.mps 4 300 $D/logs/$n.log $x)
  echo "{\"run\": \"$n\", \"problem\": \"$p\", \"arm\": \"$a\", \"seed\": $s, \"commit\": \"$V\", \"r\": $r}" >> $D/seeds.jsonl
done; done; done
echo ALLDONE
