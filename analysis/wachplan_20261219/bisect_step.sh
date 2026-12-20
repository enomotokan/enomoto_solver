#!/bin/bash
# wachplan 1T の二分探索の 1 段: es_wachb の今の HEAD を build して種 1 だけ を 600 秒で回す。
# 出力の最後の行: VERDICT good|bad <commit>
set -u
WT=/home/user/es_wachb; S=/tmp/claude-0/s/008356216540/scratchpad/wach
cd $WT; C=$(git rev-parse --short=9 HEAD)
rm -f target/release/lib_core.so; cargo build --release -q 2>&1 | grep -E "^error" -A3 | head -5
cp target/release/lib_core.so python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so || { echo "VERDICT skip $C"; exit 0; }
cd $S
for s in 1; do
  python3 drive.py bis/bis.jsonl bis_${C}_s$s=$WT:1:$s | tee -a bis/bis.out
  st=$(python3 -c "import json;print([json.loads(l)['res']['status'] for l in open('bis/bis.jsonl') if json.loads(l)['label']=='bis_${C}_s$s'][-1])")
  [ "$st" = optimal ] && { echo "VERDICT good $C"; exit 0; }
done
echo "VERDICT bad $C"
