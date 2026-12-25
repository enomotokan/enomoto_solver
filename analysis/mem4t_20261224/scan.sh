#!/bin/bash
# rss.py を種の範囲で回し、上限越え・時間切れの種を飛ばして続ける。使い方: scan.sh 開始 終わり 出力 (環境変数は rss.py と同じ。1 問の上限は約 20 秒)
s=$1; e=$2; o=$3; : > "$o"; d=$(dirname "$0")
while [ "$s" -lt "$e" ]; do
  python3 "$d/rss.py" $((e-s)) "$s" >> "$o" 2>/dev/null & p=$!; last=-1; same=0
  while kill -0 $p 2>/dev/null; do sleep 2; n=$(wc -l < "$o"); if [ "$n" = "$last" ]; then same=$((same+2)); else same=0; last=$n; fi
    [ $same -ge 20 ] && { kill -9 $p; echo "時間切れ" >> "$o"; }; done; wait $p 2>/dev/null
  l=$(grep -E '^[0-9]' "$o" | tail -1 | cut -d' ' -f1); [ -z "$l" ] && l=$((s-1)); [ "$l" -lt "$s" ] && l=$((s-1))
  [ $((l+1)) -lt "$e" ] && echo "止まった種 $((l+1))" >> "$o"; s=$((l+2))
done
