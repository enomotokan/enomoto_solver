S=$1; cd /home/user/enomoto_solver
bash scripts/build_checked.sh 2>&1 | grep -E "^error|Finished" -A9
rm -rf $S/x7; cp -r python $S/x7; rm -f $S/x7/enomoto_solver/_core.so
export OPENBLAS_NUM_THREADS=1 PYTHONPATH=$S/x7
for t in 0 1; do WIDE_SOLVER=ipm_crossover ENOMOTO_DEBUG_LPCHECK=1 ENOMOTO_LP_GAP_ORIG=$t python3 $S/w1.py 25574 2>&1 | grep -E "^P|OBJ_OFF"; done
# 札 0: 前の版 (x6) と同じか。札 1: 誤答・答えの差・定数の合い方
for s in ipm_crossover simplex; do for t in 0 1; do for a in 0 1 2; do
 WIDE_SOLVER=$s ENOMOTO_DEBUG_LPCHECK=1 ENOMOTO_LP_GAP_ORIG=$t python3 scripts/lp_fuzz_wide.py $([ $s = simplex ] && echo 20000 || echo 10000) $((a*20000)) lp > $S/g_$s$t$a.out 2> $S/g_$s$t$a.err < /dev/null &
done; wait; echo "== $s 札 $t"; grep -hE "^(seed|bad)" $S/g_$s$t?.out; done; done
