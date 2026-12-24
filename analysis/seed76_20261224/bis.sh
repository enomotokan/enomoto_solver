# git bisect run 用: build → 種 76 を 1T で 1 回。0 = 正しい (-216855.6)、1 = 許容を使いすぎた値、125 = 判定できない
S=/tmp/claude-0/s/665208778945/scratchpad; cd /home/user/es_bis; h=$(git rev-parse --short=9 HEAD)
cargo build --release --lib > $S/bis_build.log 2>&1 || { echo "$h build 失敗" | tee -a $S/bis.txt; exit 125; }
cp target/release/lib_core.so python/enomoto_solver/_core.so
o=$(REP=${REP:-1} PYTHONPATH=/home/user/es_bis/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_THREADS=1 timeout 300 python3 $S/r76.py 2>/dev/null | grep -E "破れ/許容|^[a-z_]+ (None|-?[0-9])" | tail -1)
echo "$h $(git log -1 --format=%ad --date=format:%m-%dT%H:%M) $o" | tee -a $S/bis.txt
v=$(echo "$o" | awk '{print $2}'); case "$o" in optimal*) python3 -c "import sys; sys.exit(0 if abs($v+216855.585)<0.3 else 1)";; *) exit 125;; esac
