#!/bin/bash
# git bisect run 用: neos-1601936 4T 300 秒で暫定解が 90 以下なら良し (0)、それより悪ければ悪し (1)、ビルドの失敗は 125
S=/tmp/claude-0/s/784953638110/scratchpad
cd /home/user/es_bis
cargo build --release > $S/bisbuild.log 2>&1 || exit 125
cp target/release/lib_core.so python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so || exit 125
h=$(git rev-parse --short HEAD)
out=$(cd $S && OPENBLAS_NUM_THREADS=1 python3 tsrun2.py /home/user/es_bis /home/user/es_slow2/.miplib_cache/neos-1601936.mps 4 300 $S/bis_logs/$h.log)
z=$(echo "$out" | python3 -c "import json,sys;r=json.loads(sys.stdin.read());print(r.get('objective'))")
echo "$h $(git log -1 --format=%ad --date=short) $z" >> $S/bis1601.txt
case "$z" in None|"") exit 125;; esac
python3 -c "import sys;sys.exit(0 if float('$z')<=90 else 1)"
