#!/bin/bash
# 二分探索を段ごとに回して git bisect good/bad を付ける。止まっても同じコマンドで続きから (drive.py が済んだ回を飛ばす)。
B=/tmp/claude-0/s/008356216540/scratchpad/wach/bis
cd /home/user/es_wachb
while git bisect log >/dev/null 2>&1; do
  v=$($B/step.sh 2>&1 | tee -a $B/steps.log | grep '^VERDICT' | tail -1)
  echo "$(date +%T) $v" | tee -a $B/verdicts.txt
  set -- $v; [ "$2" = skip ] && { git bisect skip >> $B/steps.log 2>&1; continue; }
  out=$(git bisect $2 2>&1); echo "$out" >> $B/steps.log
  echo "$out" | grep -q "is the first bad commit" && { echo "$out" | head -20; git bisect log > $B/bisect.log; break; }
done
