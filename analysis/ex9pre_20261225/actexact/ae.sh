# 補償を省く形 (ACTEXACT) の切・入: ex9・ex10 の 1T・4T、種 1〜2、直列 (腕の順は交互)。出力 ae.jsonl
S=/tmp/claude-0/s/096189777443/scratchpad; R=/home/user/enomoto_solver; O=$S/ae.jsonl
for s in 1 2; do for p in ex9 ex10; do for t in 1 4; do
 [ $s = 1 ] && o="0 1" || o="1 0"
 for a in $o; do ( unset ${!ENOMOTO_@}; export ENOMOTO_MIP_ACTEXACT=$a ENOMOTO_T_MIP_SEED=$s ENOMOTO_DEBUG_PRESOLVE_HASH=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH=$S/pkae2; cd /
  d=$(python3 $R/scripts/run_miplib_benchmark.py --worker-ours $R/.miplib_cache/$p.mps --time-limit 300 --threads $t 2>$S/ae.err | grep '^{' | tail -1); h=$(grep HASH $S/ae.err | md5sum | cut -c1-8)
  echo "{\"problem\": \"$p\", \"seed\": $s, \"threads\": $t, \"arm\": $a, \"hash\": \"$h\", ${d#\{}" >> $O ); done; done; done; done
python3 -c "
import json
for r in map(json.loads,open('$O')): print(r['problem'],r['threads'],r['seed'],r['arm'],r['hash'],r['status'],round(r['time'],1),r['objective'],r['nodes'])"
