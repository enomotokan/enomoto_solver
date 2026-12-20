#!/bin/bash
# Gzxc: 切り分けの実験 (先端 1T、600 秒)。行の書式: 問題 札 種 [KEY=VAL ...]。1 つずつ順に。
D=$(dirname "$(readlink -f "$0")"); R=/home/user/enomoto_solver; WT=/home/user/es_tip
M=$R/.git/measuring; printf "pid $$\nslow_coll Gzxc batch2.sh\n" > $M; trap "rm -f $M" EXIT
while read -r p tag seed envs; do
  [ -z "$p" ] && continue
  [ -s $D/$p.$tag.json ] || SEED=$seed python3 $D/../tsrun2.py $WT $R/.miplib_cache/$p.mps 1 600 $D/$p.$tag.err $envs > $D/$p.$tag.json
  echo "$p $tag $(cat $D/$p.$tag.json | cut -c1-200)"
done < ${1:-$D/exp2.txt}
echo all-done
