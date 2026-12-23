#!/bin/bash
# 貧者のプロファイラ (README 10 節): 走っている求解の worker に gdb を一定の間隔でつなぎ、全スレッドの呼び出しの道筋を拾う。
# 使い方: pmp.sh <pid> <回数> <間隔の秒> <出力>。1 行 = 1 つの標本の 1 スレッドの道筋 (関数名を ; でつなぐ)。標本の区切りは空行。
# 集計は agg.py (src の関数を含む行だけを数える)。拾うたびに worker が数十ミリ秒止まる
pid=$1; n=$2; dt=$3; out=$4
: > $out
for i in $(seq $n); do
  kill -0 $pid 2>/dev/null || break
  gdb -p $pid -batch -nx -ex "set pagination off" -ex "thread apply all bt 60" 2>/dev/null \
    | awk '/^Thread /{if(s!="")print s; s=""; next} /^#/{sub(/^#[0-9]+ +(0x[0-9a-f]+ in )?/,""); sub(/ \(.*/,""); s=s $0 ";"} END{if(s!="")print s}' >> $out
  echo >> $out
  sleep $dt
done
