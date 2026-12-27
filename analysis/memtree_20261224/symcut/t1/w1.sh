# 1T で札が生成元の残り方を変える問題の比べ (直列、600 秒)。引数: 問題:種:腕 ..
S=/tmp/claude-0/s/646460386404/scratchpad; cd /home/user/enomoto_solver; D=$S/w1; mkdir -p $D
echo "pid $$ memtree w1" > .git/measuring; trap 'rm -f .git/measuring' EXIT
for q in $*; do IFS=: read p s a <<< "$q"; o=$D/${p}_${a}_$s.out; [ $a = tre ] && x="ENOMOTO_MIP_SYMCUT=1t ENOMOTO_MIP_SYMFIXW=1" || x="A=1"
f=.miplib_cache/$p.mps; [ -f $f ] || f=/home/user/miplib_dl/$p.mps
OPENBLAS_NUM_THREADS=1 PYTHONHASHSEED=0 ENOMOTO_T_MIP_SEED=$s PYTHONPATH=/home/user/es_ab/st4/python env ENOMOTO_MIP_LOG=1 $x python3 scripts/run_miplib_benchmark.py --worker-ours $f --time-limit 600 --threads 1 > $o 2>&1
echo "$p $a $s $(grep -E '^\{' $o | tail -1 | python3 -c 'import sys,json; r=json.loads(sys.stdin.readline()); print(r["status"],r.get("objective"),r.get("bound"),r.get("nodes"),r.get("time"))') | $(grep -oE 'after the restart keeps [0-9]+ of [0-9]+' $o | grep -oE '[0-9]+ of [0-9]+' | tr '\n' ',') | $(grep -oE 'pseudocost observations.*nodes [0-9]+' $o | grep -oE 'nodes [0-9]+' | tr '\n' ',')"; done; echo W1DONE
