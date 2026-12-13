#!/bin/bash
# 終わりの際だけ標本を取る (gtail.sh と同じで、標準出力 (worker の結果の JSON) を <出力>.json に残す): bash gtail2.sh <出力> <始める秒> <間隔> -- 命令...
# 命令を起動し、<始める秒> から終わるまで間隔ごとに gdb で全スレッドのスタックを取る。標準エラーは <出力>.err (行に起動からの秒を付ける)
OUT=$1; FROM=$2; GAP=$3; shift 4
T0=$(date +%s.%N)
( "$@" 2>&1 >$OUT.json | while IFS= read -r l; do printf '%.3f\t%s\n' "$(echo "$(date +%s.%N) - $T0" | bc)" "$l"; done > $OUT.err ) &
sleep 1
PID=$(pgrep -n -x -f "python[0-9.]* scripts/run_miplib_benchmark.py --worker-ours.*")
: > $OUT
while kill -0 $PID 2>/dev/null; do
  el=$(echo "$(date +%s.%N) - $T0" | bc)
  if (( $(echo "$el >= $FROM" | bc) )); then
    echo "=== SAMPLE $el" >> $OUT
    timeout 20 gdb -p $PID -batch -nx -ex "set pagination off" -ex "thread apply all bt 50" 2>/dev/null | grep -E "^Thread|^#" >> $OUT
    sleep $GAP
  else
    sleep 1
  fi
done
wait
