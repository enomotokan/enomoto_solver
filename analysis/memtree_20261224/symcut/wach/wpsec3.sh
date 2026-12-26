# 今の既定 (mew、ACFIX なし) の wachplan と mushroom-best。def: 札なし、fix: SYMCUT + SYMFIXW
S=/tmp/claude-0/s/646460386404/scratchpad; cd /home/user/enomoto_solver; D=$S/wpd; mkdir -p $D
while pgrep -f scr.sh >/dev/null; do sleep 10; done
echo "pid $$ memtree wpsec3" > .git/measuring; trap 'rm -f .git/measuring' EXIT
for q in 4:1:def 4:1:fix 4:2:fix 4:2:def 1:1:def 1:1:fix 4:3:def 4:3:fix 4:4:fix 4:4:def; do IFS=: read t s a <<< "$q"; o=$D/${a}_${t}_$s.out; [ $a = fix ] && x="ENOMOTO_MIP_SYMCUT=1 ENOMOTO_MIP_SYMFIXW=1" || x="A=1"
OPENBLAS_NUM_THREADS=1 ENOMOTO_T_MIP_SEED=$s PYTHONPATH=/home/user/es_ab/sf2/python env ENOMOTO_MIP_LOG=1 $x python3 scripts/run_miplib_benchmark.py --worker-ours /home/user/miplib_dl/wachplan.mps --time-limit 600 --threads $t > $o 2>&1
echo "$a ${t}T $s $(grep -E '^\{' $o | tail -1 | python3 -c 'import sys,json; r=json.loads(sys.stdin.readline()); print(r["status"],r.get("objective"),r.get("nodes"),r.get("time"))') | $(grep -oE 'after the restart keeps [0-9]+ of [0-9]+' $o | grep -oE '[0-9]+ of [0-9]+' | tr '\n' ',') | $(grep -oE 'pseudocost observations.*nodes [0-9]+' $o | grep -oE 'nodes [0-9]+' | tr '\n' ',')"; done; echo WPDONE
