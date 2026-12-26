# rk.sh 作業木 本数 並べる数: restart_keeps_the_better_incumbent を混んだ台で繰り返し、落ちた数を数える
S=/tmp/claude-0/s/879952414304/scratchpad; cd $1 || exit 1; export CARGO_TARGET_DIR=/home/user/es_main/target LD_LIBRARY_PATH=/usr/local/lib
C="target.x86_64-unknown-linux-gnu.rustflags=[\"-C\",\"link-arg=-L/usr/local/lib\",\"-C\",\"link-arg=-lpython3.13\"]"
B=$(cargo test --release --config "$C" --lib --no-run 2>&1 | grep -o '/home/user/es_main/target/release/deps/[a-z_]*-[0-9a-f]*' | tail -1); echo "$B"; cp $B $S/rk_test || exit 1
D=$S/rk_out; rm -rf $D; mkdir $D
for p in 1 $3; do seq $2 | xargs -P $p -I{} sh -c "$S/rk_test restart_keeps_the_better_incumbent > $D/${p}_{}.txt 2>&1"; echo "同時 $p: 走った $(grep -l 'running 1 test' $D/${p}_*.txt | wc -l) 通った $(grep -l 'test result: ok. 1 passed' $D/${p}_*.txt | wc -l) 落ちた $(grep -l 'FAILED' $D/${p}_*.txt | wc -l)"; grep -h -A3 panicked $D/${p}_*.txt | grep -v panicked | sort | uniq -c | sort -rn | head -6; done; echo RK_END
