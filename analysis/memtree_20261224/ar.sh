# sm.sh 版 スレッド 秒 札 [ENV..]: sp98ar の RSS と、いくつかの時刻の smaps のまとめ
S=/tmp/claude-0/s/646460386404/scratchpad; cd /home/user/enomoto_solver
echo 1000 > /proc/self/oom_score_adj
v=$1; t=$2; l=$3; f=$4; shift 4
env "$@" PYTHONPATH=/home/user/es_ab/$v/python OPENBLAS_NUM_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_LOG=1 python3 scripts/run_miplib_benchmark.py --worker-ours /home/user/miplib_dl/sp98ar.mps --time-limit $l --threads $t > $S/ar_$f.out 2> $S/ar_$f.err &
P=$!; t0=$(date +%s); : > $S/ar_$f.rss; : > $S/ar_$f.smaps
while kill -0 $P 2>/dev/null; do n=$(($(date +%s)-t0)); r=$(awk '/VmRSS/{print int($2/1024)}' /proc/$P/status 2>/dev/null); echo "$n $r" >> $S/ar_$f.rss; [ "${r:-0}" -gt 12600 ] && kill $P; [ $n -ge ${CUT:-9999} ] && kill $P
case $n in 30|60|100|150|200|300|450|590) echo "== $n rss $r" >> $S/ar_$f.smaps; awk '/^[0-9a-f]+-[0-9a-f]+ /{a=$1" "$6} /^Size:/{z=$2} /^Rss:/{if($2>51200)print a,"size",int(z/1024),"rss",int($2/1024)}' /proc/$P/smaps >> $S/ar_$f.smaps;; esac; sleep 1; done
