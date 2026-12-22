#!/bin/bash
# Gzxc: 1 ノード LP の反復の切り分け (先端 1T)。行の書式: MPS の道 札 秒 [KEY=VAL ...]。1 つずつ順に。
D=$(dirname "$(readlink -f "$0")"); R=/home/user/enomoto_solver; WT=/home/user/es_tip
M=$R/.git/measuring; printf "pid $$\nslow_coll Gzxc batch3.sh\n" > $M; trap "rm -f $M" EXIT
while read -r mps tag tl envs; do
  [ -z "$mps" ] && continue; p=$(basename $mps .mps)
  [ -s $D/$p.$tag.json ] || SEED=1 python3 $D/../tsrun2.py $WT $mps 1 $tl $D/$p.$tag.err $envs > $D/$p.$tag.json
  echo "$p $tag $(grep -h 'node diag' $D/$p.$tag.err | cut -c20-200) | $(cut -c1-120 $D/$p.$tag.json)"
done < ${1:-$D/exp3.txt}
echo all-done
