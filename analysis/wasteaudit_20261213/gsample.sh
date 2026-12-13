#!/bin/bash
# 貧乏人のプロファイラ: bash gsample.sh <出力> <秒> <間隔> -- 命令...  (命令を起動し、子の python の全スレッドのスタックを間隔ごとに gdb で取る)
OUT=$1; DUR=$2; GAP=$3; shift 4
"$@" > /dev/null 2> $OUT.err &
PID=$!
sleep 2
end=$((SECONDS + DUR))
: > $OUT
while [ $SECONDS -lt $end ] && kill -0 $PID 2>/dev/null; do
  echo "=== SAMPLE $SECONDS" >> $OUT
  timeout 20 gdb -p $PID -batch -nx -ex "set pagination off" -ex "thread apply all bt 40" 2>/dev/null | grep -E "^Thread|^#" >> $OUT
  sleep $GAP
done
wait $PID
