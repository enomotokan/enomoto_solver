cd /home/user/enomoto_solver; S=/tmp/claude-0/s/696821459100/scratchpad; T=$S/wt2
eval "$(sed -n '/^run(){/p' $S/rss3.sh)"
(cd $T && CARGO_PROFILE_RELEASE_DEBUG=line-tables-only CARGO_PROFILE_RELEASE_STRIP=none RUSTFLAGS="-C force-frame-pointers=yes" cargo build --release --target-dir $T/target_ml 2>&1 | grep -E "^error|Finished" -A6; cp target_ml/release/lib_core.so python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so)
export MEMLIVE_OUT=$S/rss/live2.txt; run t live2_t 300 $T
python3 analysis/memtree_20261224/livesum.py $MEMLIVE_OUT $T/target_ml/release/lib_core.so 25
awk 'NR%8==0{printf "%s:%.1f ",$1,$2/1048576}' $S/rss/live2_t.rss
