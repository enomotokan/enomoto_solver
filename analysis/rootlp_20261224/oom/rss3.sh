cd /home/user/enomoto_solver; S=/tmp/claude-0/s/696821459100/scratchpad; T=$S/wt2; so=python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so
while pgrep -x cargo >/dev/null; do sleep 2; done
run(){ env ENOMOTO_MIP_ROOTLP_CRASH=$1 ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_THREADS=4 OPENBLAS_NUM_THREADS=1 PYTHONPATH=$4/python python3 scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/neos-873061.mps --time-limit $3 --threads 4 > $S/rss/$2.out 2> $S/rss/$2.err & p=$!; t0=$(date +%s); : > $S/rss/$2.rss; while kill -0 $p 2>/dev/null; do r=$(awk '/VmRSS/{print $2}' /proc/$p/status 2>/dev/null); echo "$(( $(date +%s)-t0 )) $r $(wc -l < $S/rss/$2.err)" >> $S/rss/$2.rss; sleep 2; done; wait $p; echo "$2 rc=$?"; }
# 先端そのまま
(cd $T && git status --short | head; cargo build --release 2>&1 | grep -E "^error|Finished"; cp target/release/lib_core.so $so) || exit 1
run t tip_t 300 $T
# 持ち主を採る版: 生きている量が 6 GB を越えたら、写しを書いて止める
(cd $T && python3 analysis/memtree_20261224/memlive.py $T && python3 - <<'P'
f='src/lib.rs'; s=open(f).read()
a="            RSS.store(rss, Relaxed);\n"; assert s.count(a)==1
s=s.replace(a,a+"            if l > 6_000_000_000 { drop(g); dump(); unsafe { _exit(7) } }\n")
b="    extern \"C\" { fn atexit("; assert s.count(b)==1
s=s.replace(b,"    extern \"C\" { fn _exit(c: i32) -> !; fn atexit(")
open(f,'w').write(s)
P
RUSTFLAGS="-C force-frame-pointers=yes" cargo build --release --target-dir $T/target_ml 2>&1 | grep -E "^error|Finished" -A6; cp target_ml/release/lib_core.so $so) || exit 1
export MEMLIVE_OUT=$S/rss/live.txt; run t live_t 300 $T
python3 analysis/memtree_20261224/livesum.py $S/rss/live.txt $T/target_ml/release/lib_core.so 25
for f in $S/rss/tip_t.rss $S/rss/live_t.rss; do echo "$(basename $f) $(awk 'NR%10==0{printf "%s:%.1f ",$1,$2/1048576} $2>m{m=$2} END{printf " 最大 %.1f GB",m/1048576}' $f)"; done
