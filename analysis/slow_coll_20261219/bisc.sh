#!/bin/bash
# git bisect run 用: neos-957143 1T 90 秒で最適まで閉じれば良し (0)、時間切れなら悪し (1)、ビルド失敗は 125
S=/tmp/claude-0/s/681311164565/scratchpad
cd /home/user/es_s100diag
cargo build --release > $S/bisbuild.log 2>&1 || exit 125
cp target/release/lib_core.so python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so || exit 125
h=$(git rev-parse --short HEAD)
out=$(cd $S && OPENBLAS_NUM_THREADS=1 python3 tsrun2.py /home/user/es_s100diag $S/mc/neos-957143.mps 1 90 $S/bis_logs/$h.log)
st=$(echo "$out" | python3 -c "import json,sys;r=json.loads(sys.stdin.read());print(r.get('status'),r.get('time'),r.get('nodes'))")
echo "$h $(git log -1 --format=%ad --date=short) $st" >> $S/bisc.txt
case "$st" in optimal*) exit 0;; time_limit*) exit 1;; *) exit 125;; esac
