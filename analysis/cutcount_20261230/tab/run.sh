#!/bin/bash
# 書き出しと 2 点の数え: bash run.sh 作業の置き場 並列数 根の秒 出力.jsonl < 問題の名前。済んだ問題は飛ばす。大きい書き出しは数えた後に消す
export O=$1 T=$3 OUT=$4 D=$(cd "$(dirname "$0")" && pwd)
one(){ grep -q "\"p\": \"$1\"" $OUT 2>/dev/null && return; echo $1 | bash $D/dump.sh $O 1 $T
 for k in a b; do ls $O/$1@_$k*.bin >/dev/null 2>&1 || { echo "{\"p\": \"$1\", \"pt\": \"$k\", \"err\": \"書き出しなし\"}" >> $OUT; continue; }
  r=$(cd $D && OPENBLAS_NUM_THREADS=1 timeout 700 python3 evalone.py $O/$1@ $k 2>$O/$1.$k.err | tail -1); c=${PIPESTATUS[0]}
  [ -n "$r" ] && echo "$r" >> $OUT || echo "{\"p\": \"$1\", \"pt\": \"$k\", \"err\": \"$(tail -1 $O/$1.$k.err | tr -d '\"\\' | cut -c1-150)\"}" >> $OUT; done
 rm -f $O/$1@*.bin $O/$1@*.mps; }
export -f one; xargs -P $2 -I{} bash -c 'one {}'
