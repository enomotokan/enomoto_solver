#!/bin/bash
# HEAD5 の追加の依頼 (2026-12-22): nu25-pr12 を 4T・1T・種 4〜5 で既定と SYM_UNION=3 で解く (種 1〜3 は verify3.sh の seed 節)。結果は v3.jsonl (sec nu25)。
# リポジトリの根から: bash analysis/slow_coll_20261219/symfix/unslow/nu25.sh
cd "$(dirname "$0")/../../../.."
export PYTHONPATH=$PWD/python
D=analysis/slow_coll_20261219/symfix/unslow; S=analysis/slow_coll_20261219/symfix; mkdir -p $D/logs3
V=$(git rev-parse --short HEAD); p=nu25-pr12
for t in 4 1; do for s in 4 5; do for a in def u3; do
  n=nu25_${p}_${a}_t${t}_s$s
  grep -q "\"run\": \"$n\"" $D/v3.jsonl && continue
  x=""; [ $a = u3 ] && x=ENOMOTO_MIP_SYM_UNION=3
  r=$(SEED=$s python3 $S/abx/tsrun3.py $PWD $PWD/.miplib_cache/$p.mps $t 600 $D/logs3/$n.log $x)
  echo "{\"run\": \"$n\", \"sec\": \"nu25\", \"problem\": \"$p\", \"arm\": \"$a\", \"seed\": $s, \"threads\": $t, \"commit\": \"$V\", \"r\": $r}" >> $D/v3.jsonl
done; done; done
