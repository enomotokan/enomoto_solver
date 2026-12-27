# 今の既定 (mew、ACFIX なし) の wachplan。def: 札なし、tre: SYMCUT=1t + SYMFIXW=1 (木に入った後の再スタートでも生成元を残す)
S=/tmp/claude-0/s/646460386404/scratchpad; cd /home/user/enomoto_solver; D=$S/wpt; mkdir -p $D
while pgrep -f pushloop.sh >/dev/null; do sleep 5; done; cat $S/pl.out
echo "pid $$ memtree wpsec4" > .git/measuring; trap 'rm -f .git/measuring' EXIT
for q in $*; do IFS=: read t s a <<< "$q"; o=$D/${a}_${t}_$s.out; [ $a = tre ] && x="ENOMOTO_MIP_SYMCUT=1t ENOMOTO_MIP_SYMFIXW=1" || x="A=1"
OPENBLAS_NUM_THREADS=1 ENOMOTO_T_MIP_SEED=$s PYTHONPATH=/home/user/es_ab/st3/python env ENOMOTO_MIP_LOG=1 $x python3 scripts/run_miplib_benchmark.py --worker-ours /home/user/miplib_dl/wachplan.mps --time-limit 600 --threads $t > $o 2>&1
echo "$a ${t}T $s $(grep -E '^\{' $o | tail -1 | python3 -c 'import sys,json; r=json.loads(sys.stdin.readline()); print(r["status"],r.get("objective"),r.get("nodes"),r.get("time"))') | $(grep -oE 'after the restart keeps [0-9]+ of [0-9]+' $o | grep -oE '[0-9]+ of [0-9]+' | tr '\n' ',') | $(grep -oE 'pseudocost observations.*nodes [0-9]+' $o | grep -oE 'nodes [0-9]+' | tr '\n' ',')"; done; echo WPDONE
